package claude

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os/exec"
	"strings"

	"claudecodeproxy/internal/types"
)

// Runner abstracts CLI invocation so it can be replaced in tests.
type Runner interface {
	Run(ctx context.Context, model string, prompt string, tempDir string) (*types.CLIResult, error)
	RunStreaming(ctx context.Context, model string, prompt string, tempDir string) (io.ReadCloser, WaitFunc, error)
}

// RunOptions are request-scoped CLI controls supported by this proxy.
type RunOptions struct {
	Effort string
}

// OptionsRunner extends Runner with request-scoped controls.
type OptionsRunner interface {
	Runner
	RunWithOptions(ctx context.Context, model string, prompt string, tempDir string, options RunOptions) (*types.CLIResult, error)
	RunStreamingWithOptions(ctx context.Context, model string, prompt string, tempDir string, options RunOptions) (io.ReadCloser, WaitFunc, error)
}

// RunnerConfig contains server-controlled Claude CLI capabilities. These values
// are never accepted from an HTTP request.
type RunnerConfig struct {
	MaxConcurrent   int
	ToolsConfigured bool
	Tools           []string
	MCPConfigs      []string
	StrictMCPConfig bool
}

// WaitFunc waits for the CLI process to finish.
type WaitFunc func() error

// CLIRunner invokes the real Claude CLI with concurrency limiting.
type CLIRunner struct {
	sem    chan struct{}
	config RunnerConfig
}

// NewCLIRunner creates a CLIRunner that allows at most maxConcurrent CLI processes.
func NewCLIRunner(maxConcurrent int) *CLIRunner {
	return NewCLIRunnerWithConfig(RunnerConfig{MaxConcurrent: maxConcurrent})
}

// NewCLIRunnerWithConfig creates a CLIRunner with server-controlled capabilities.
func NewCLIRunnerWithConfig(config RunnerConfig) *CLIRunner {
	if config.MaxConcurrent < 1 {
		config.MaxConcurrent = 1
	}
	config.Tools = append([]string(nil), config.Tools...)
	config.MCPConfigs = append([]string(nil), config.MCPConfigs...)
	return &CLIRunner{
		sem:    make(chan struct{}, config.MaxConcurrent),
		config: config,
	}
}

func (c *CLIRunner) acquire(ctx context.Context) error {
	select {
	case c.sem <- struct{}{}:
		return nil
	case <-ctx.Done():
		return fmt.Errorf("request cancelled while waiting for available CLI slot: %w", ctx.Err())
	}
}

func (c *CLIRunner) release() {
	<-c.sem
}

func (c *CLIRunner) Run(ctx context.Context, model string, prompt string, tempDir string) (*types.CLIResult, error) {
	return c.RunWithOptions(ctx, model, prompt, tempDir, RunOptions{})
}

func (c *CLIRunner) RunWithOptions(ctx context.Context, model string, prompt string, tempDir string, options RunOptions) (*types.CLIResult, error) {
	if err := c.acquire(ctx); err != nil {
		return nil, err
	}
	defer c.release()

	cmd := c.buildCommand(ctx, model, "json", false, tempDir, options)
	cmd.Stdin = strings.NewReader(prompt)

	var stdout, stderr bytes.Buffer
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr

	if err := cmd.Run(); err != nil {
		return nil, formatCLIProcessError(err, stdout.Bytes(), stderr.Bytes())
	}

	var result types.CLIResult
	if err := json.Unmarshal(stdout.Bytes(), &result); err != nil {
		return nil, fmt.Errorf("parsing CLI output: %w", err)
	}

	if result.IsError {
		return nil, fmt.Errorf("claude CLI error: %s", result.Result)
	}

	return &result, nil
}

const maxCLIErrorDetail = 4096

func formatCLIProcessError(runErr error, stdout, stderr []byte) error {
	var details []string
	stdoutText := strings.TrimSpace(string(stdout))
	stderrText := strings.TrimSpace(string(stderr))

	if stdoutText != "" {
		var result types.CLIResult
		if err := json.Unmarshal(stdout, &result); err == nil {
			if result.TerminalReason != "" {
				details = append(details, "terminal_reason="+result.TerminalReason)
			}
			if result.APIErrorStatus != 0 {
				details = append(details, fmt.Sprintf("api_error_status=%d", result.APIErrorStatus))
			}
			if result.Subtype != "" {
				details = append(details, "subtype="+result.Subtype)
			}
			if result.Result != "" {
				details = append(details, "result="+quoteCLIErrorDetail(result.Result))
			}
		} else {
			details = append(details, "stdout="+quoteCLIErrorDetail(stdoutText))
		}
	}
	if stderrText != "" {
		details = append(details, "stderr="+quoteCLIErrorDetail(stderrText))
	}

	if len(details) == 0 {
		return fmt.Errorf("claude CLI: %w (no stdout or stderr)", runErr)
	}
	return fmt.Errorf("claude CLI: %w: %s", runErr, strings.Join(details, ", "))
}

func quoteCLIErrorDetail(value string) string {
	if len(value) > maxCLIErrorDetail {
		value = value[:maxCLIErrorDetail] + "...[truncated]"
	}
	return fmt.Sprintf("%q", value)
}

func (c *CLIRunner) RunStreaming(ctx context.Context, model string, prompt string, tempDir string) (io.ReadCloser, WaitFunc, error) {
	return c.RunStreamingWithOptions(ctx, model, prompt, tempDir, RunOptions{})
}

func (c *CLIRunner) RunStreamingWithOptions(ctx context.Context, model string, prompt string, tempDir string, options RunOptions) (io.ReadCloser, WaitFunc, error) {
	if err := c.acquire(ctx); err != nil {
		return nil, nil, err
	}

	cmd := c.buildCommand(ctx, model, "stream-json", true, tempDir, options)
	cmd.Stdin = strings.NewReader(prompt)

	stdout, err := cmd.StdoutPipe()
	if err != nil {
		c.release()
		return nil, nil, fmt.Errorf("creating stdout pipe: %w", err)
	}

	if err := cmd.Start(); err != nil {
		c.release()
		return nil, nil, fmt.Errorf("starting claude CLI: %w", err)
	}

	// Release the semaphore slot when the caller finishes with the process.
	wait := func() error {
		defer c.release()
		return cmd.Wait()
	}

	return stdout, wait, nil
}

func (c *CLIRunner) buildCommand(ctx context.Context, model string, outputFormat string, streaming bool, tempDir string, options RunOptions) *exec.Cmd {
	args := []string{
		"-p",
		"--output-format", outputFormat,
		"--model", model,
		"--dangerously-skip-permissions",
	}
	if options.Effort != "" {
		args = append(args, "--effort", options.Effort)
	}
	if c.config.ToolsConfigured {
		args = append(args, "--tools", strings.Join(c.config.Tools, ","))
	}
	if len(c.config.MCPConfigs) > 0 {
		args = append(args, "--mcp-config")
		args = append(args, c.config.MCPConfigs...)
	}
	if c.config.StrictMCPConfig {
		args = append(args, "--strict-mcp-config")
	}
	if streaming {
		args = append(args, "--verbose", "--include-partial-messages")
	}
	if tempDir != "" {
		args = append(args, "--add-dir", tempDir)
	}
	return exec.CommandContext(ctx, "claude", args...)
}
