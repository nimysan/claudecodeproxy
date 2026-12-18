package main

import (
	"context"
	"fmt"
	"os"
	"strconv"
	"strings"

	"claudecodeproxy/internal/claude"
	"claudecodeproxy/internal/server"

	"github.com/spf13/cobra"
)

var version = "dev"

func main() {
	var port int
	var host string
	var maxConcurrent int
	var modelsConfig string
	var cliTools string
	var mcpConfigs []string
	var strictMCPConfig bool

	rootCmd := &cobra.Command{
		Use:     "claudecodeproxy",
		Short:   "Anthropic Messages API proxy for Claude CLI",
		Version: version,
		RunE: func(cmd *cobra.Command, args []string) error {
			// Env vars override defaults but flags override env
			if !cmd.Flags().Changed("port") {
				if p := os.Getenv("PORT"); p != "" {
					if v, err := strconv.Atoi(p); err == nil {
						port = v
					}
				}
			}
			if !cmd.Flags().Changed("host") {
				if h := os.Getenv("HOST"); h != "" {
					host = h
				}
			}
			if !cmd.Flags().Changed("max-concurrent") {
				if m := os.Getenv("MAX_CONCURRENT"); m != "" {
					if v, err := strconv.Atoi(m); err == nil {
						maxConcurrent = v
					}
				}
			}

			if !cmd.Flags().Changed("models-config") {
				if path := os.Getenv("MODELS_CONFIG"); path != "" {
					modelsConfig = path
				}
			}

			toolsConfigured := cmd.Flags().Changed("cli-tools")
			if !toolsConfigured {
				if value, ok := os.LookupEnv("CLI_TOOLS"); ok {
					cliTools = value
					toolsConfigured = true
				}
			}
			if !cmd.Flags().Changed("mcp-config") {
				if value := os.Getenv("MCP_CONFIG"); value != "" {
					mcpConfigs = splitCommaSeparated(value)
				}
			}
			if !cmd.Flags().Changed("strict-mcp-config") {
				if value := os.Getenv("STRICT_MCP_CONFIG"); value != "" {
					parsed, err := strconv.ParseBool(value)
					if err != nil {
						return fmt.Errorf("invalid STRICT_MCP_CONFIG: %w", err)
					}
					strictMCPConfig = parsed
				}
			}

			if os.Getenv("CLAUDE_CODE_OAUTH_TOKEN") == "" {
				fmt.Fprintln(os.Stderr, "warning: CLAUDE_CODE_OAUTH_TOKEN is not set")
			}

			models, err := claude.LoadModelRegistry(modelsConfig)
			if err != nil {
				return err
			}
			runnerConfig := claude.RunnerConfig{
				MaxConcurrent:   maxConcurrent,
				ToolsConfigured: toolsConfigured,
				Tools:           splitCommaSeparated(cliTools),
				MCPConfigs:      mcpConfigs,
				StrictMCPConfig: strictMCPConfig,
			}
			srv := server.NewWithConfig(host, port, models, runnerConfig)
			return srv.Start(context.Background())
		},
	}

	rootCmd.Flags().IntVarP(&port, "port", "p", 3456, "listen port")
	rootCmd.Flags().StringVar(&host, "host", "127.0.0.1", "bind address")
	rootCmd.Flags().IntVar(&maxConcurrent, "max-concurrent", 10, "max concurrent CLI processes")
	rootCmd.Flags().StringVar(&modelsConfig, "models-config", "", "path to model registry JSON (embedded defaults when empty)")
	rootCmd.Flags().StringVar(&cliTools, "cli-tools", "", "comma-separated server-controlled Claude CLI tools (empty disables tools)")
	rootCmd.Flags().StringSliceVar(&mcpConfigs, "mcp-config", nil, "server-controlled Claude CLI MCP config paths")
	rootCmd.Flags().BoolVar(&strictMCPConfig, "strict-mcp-config", false, "ignore MCP servers outside --mcp-config")

	if err := rootCmd.Execute(); err != nil {
		os.Exit(1)
	}
}

func splitCommaSeparated(value string) []string {
	if strings.TrimSpace(value) == "" {
		return nil
	}
	parts := strings.Split(value, ",")
	result := make([]string, 0, len(parts))
	for _, part := range parts {
		if trimmed := strings.TrimSpace(part); trimmed != "" {
			result = append(result, trimmed)
		}
	}
	return result
}
