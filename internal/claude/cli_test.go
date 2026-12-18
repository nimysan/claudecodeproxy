package claude

import (
	"context"
	"errors"
	"strings"
	"testing"
)

func TestFormatCLIProcessError_ParsesJSONStdout(t *testing.T) {
	stdout := []byte(`{
		"type":"result",
		"subtype":"success",
		"is_error":true,
		"terminal_reason":"api_error",
		"api_error_status":429,
		"result":"Rate limit exceeded"
	}`)

	err := formatCLIProcessError(errors.New("exit status 1"), stdout, nil)
	message := err.Error()
	for _, want := range []string{
		"exit status 1",
		"terminal_reason=api_error",
		"api_error_status=429",
		"subtype=success",
		`result="Rate limit exceeded"`,
	} {
		if !strings.Contains(message, want) {
			t.Fatalf("expected error to contain %q, got %q", want, message)
		}
	}
}

func TestFormatCLIProcessError_IncludesRawStreams(t *testing.T) {
	err := formatCLIProcessError(
		errors.New("exit status 1"),
		[]byte("not-json stdout"),
		[]byte("stderr detail"),
	)
	message := err.Error()
	if !strings.Contains(message, `stdout="not-json stdout"`) {
		t.Fatalf("expected stdout detail, got %q", message)
	}
	if !strings.Contains(message, `stderr="stderr detail"`) {
		t.Fatalf("expected stderr detail, got %q", message)
	}
}

func TestFormatCLIProcessError_ReportsEmptyOutput(t *testing.T) {
	err := formatCLIProcessError(errors.New("exit status 1"), nil, nil)
	if !strings.Contains(err.Error(), "no stdout or stderr") {
		t.Fatalf("expected empty-output diagnostic, got %q", err)
	}
}

func TestQuoteCLIErrorDetail_Truncates(t *testing.T) {
	quoted := quoteCLIErrorDetail(strings.Repeat("x", maxCLIErrorDetail+100))
	if !strings.Contains(quoted, "...[truncated]") {
		t.Fatalf("expected truncation marker, got %q", quoted)
	}
}

func TestBuildCommand_AppliesRequestAndServerControls(t *testing.T) {
	runner := NewCLIRunnerWithConfig(RunnerConfig{
		MaxConcurrent:   2,
		ToolsConfigured: true,
		Tools:           []string{"Read", "Bash(git *)"},
		MCPConfigs:      []string{"one.json", "two.json"},
		StrictMCPConfig: true,
	})
	cmd := runner.buildCommand(
		context.Background(),
		"claude-sonnet-5-5",
		"stream-json",
		true,
		"/media",
		RunOptions{Effort: "high"},
	)
	joined := strings.Join(cmd.Args, " ")
	for _, want := range []string{
		"--effort high",
		"--tools Read,Bash(git *)",
		"--mcp-config one.json two.json",
		"--strict-mcp-config",
		"--verbose --include-partial-messages",
		"--add-dir /media",
	} {
		if !strings.Contains(joined, want) {
			t.Fatalf("expected command to contain %q, got %q", want, joined)
		}
	}
}

func TestBuildCommand_CanDisableTools(t *testing.T) {
	runner := NewCLIRunnerWithConfig(RunnerConfig{
		MaxConcurrent:   1,
		ToolsConfigured: true,
	})
	cmd := runner.buildCommand(context.Background(), "claude-haiku-5-5", "json", false, "", RunOptions{})
	for index, arg := range cmd.Args {
		if arg == "--tools" {
			if index+1 >= len(cmd.Args) || cmd.Args[index+1] != "" {
				t.Fatalf("expected an empty --tools value, got %v", cmd.Args)
			}
			return
		}
	}
	t.Fatalf("expected --tools flag, got %v", cmd.Args)
}
