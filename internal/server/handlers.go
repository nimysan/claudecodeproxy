package server

import (
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"strings"

	"claudecodeproxy/internal/claude"
	"claudecodeproxy/internal/converter"
	"claudecodeproxy/internal/media"
	"claudecodeproxy/internal/types"
)

func (s *Server) HealthHandler(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	w.Write([]byte(`{"status":"ok"}`))
}

func (s *Server) MessagesHandler(w http.ResponseWriter, r *http.Request) {
	var req types.MessagesRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, "invalid_request_error", "invalid request body: "+err.Error())
		return
	}

	if req.Model == "" {
		writeError(w, http.StatusBadRequest, "invalid_request_error", "model is required")
		return
	}
	if len(req.Messages) == 0 {
		writeError(w, http.StatusBadRequest, "invalid_request_error", "messages is required")
		return
	}
	if req.MaxTokens <= 0 {
		writeError(w, http.StatusBadRequest, "invalid_request_error", "max_tokens must be greater than zero")
		return
	}
	if req.Temperature != nil {
		writeError(w, http.StatusBadRequest, "invalid_request_error", "temperature is not supported by the Claude CLI backend")
		return
	}
	if hasNonEmptyJSONArray(req.Tools) {
		writeError(w, http.StatusBadRequest, "invalid_request_error", "tools is not supported by the Claude CLI backend")
		return
	}
	for name, value := range map[string]json.RawMessage{
		"tool_choice":   req.ToolChoice,
		"thinking":      req.Thinking,
		"cache_control": req.CacheControl,
	} {
		if hasJSONValue(value) {
			writeError(w, http.StatusBadRequest, "invalid_request_error", name+" is not supported by the Claude CLI backend")
			return
		}
	}

	effort := ""
	if req.OutputConfig != nil {
		effort = strings.TrimSpace(req.OutputConfig.Effort)
		switch effort {
		case "", "low", "medium", "high", "xhigh", "max":
		default:
			writeError(w, http.StatusBadRequest, "invalid_request_error", "output_config.effort must be one of low, medium, high, xhigh, or max")
			return
		}
	}
	options := claude.RunOptions{Effort: effort}

	cliModel, err := s.models.MapModel(req.Model)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid_request_error", err.Error())
		return
	}

	prompt, tempFiles, err := converter.ConvertMessages(req.System, req.Messages)
	if err != nil {
		writeError(w, http.StatusInternalServerError, "api_error", "converting messages: "+err.Error())
		return
	}
	defer media.Cleanup(tempFiles)

	// Determine temp dir for --add-dir flag
	tempDir := ""
	if len(tempFiles) > 0 {
		tempDir = media.TempDir
	}

	if req.Stream {
		s.handleStreaming(w, r, req.Model, cliModel, prompt, tempDir, options)
	} else {
		s.handleNonStreaming(w, r, req.Model, cliModel, prompt, tempDir, options)
	}
}

func (s *Server) handleNonStreaming(w http.ResponseWriter, r *http.Request, apiModel, cliModel, prompt, tempDir string, options claude.RunOptions) {
	var result *types.CLIResult
	var err error
	if runner, ok := s.runner.(claude.OptionsRunner); ok {
		result, err = runner.RunWithOptions(r.Context(), cliModel, prompt, tempDir, options)
	} else if options.Effort == "" {
		result, err = s.runner.Run(r.Context(), cliModel, prompt, tempDir)
	} else {
		err = fmt.Errorf("configured runner does not support effort")
	}
	if err != nil {
		log.Printf("CLI error: %v", err)
		writeError(w, http.StatusInternalServerError, "api_error", "claude CLI error: "+err.Error())
		return
	}

	resp := converter.BuildResponse(apiModel, result)
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(resp)
}

func (s *Server) handleStreaming(w http.ResponseWriter, r *http.Request, apiModel, cliModel, prompt, tempDir string, options claude.RunOptions) {
	var stdout io.ReadCloser
	var wait claude.WaitFunc
	var err error
	if runner, ok := s.runner.(claude.OptionsRunner); ok {
		stdout, wait, err = runner.RunStreamingWithOptions(r.Context(), cliModel, prompt, tempDir, options)
	} else if options.Effort == "" {
		stdout, wait, err = s.runner.RunStreaming(r.Context(), cliModel, prompt, tempDir)
	} else {
		err = fmt.Errorf("configured runner does not support effort")
	}
	if err != nil {
		log.Printf("CLI streaming error: %v", err)
		writeError(w, http.StatusInternalServerError, "api_error", "claude CLI error: "+err.Error())
		return
	}

	if err := converter.StreamResponse(r.Context(), apiModel, stdout, w); err != nil {
		log.Printf("streaming error: %v", err)
	}

	if err := wait(); err != nil {
		log.Printf("CLI streaming wait error: %v", err)
	}
}

func hasJSONValue(value json.RawMessage) bool {
	trimmed := strings.TrimSpace(string(value))
	return trimmed != "" && trimmed != "null"
}

func hasNonEmptyJSONArray(value json.RawMessage) bool {
	if !hasJSONValue(value) {
		return false
	}
	var items []json.RawMessage
	if err := json.Unmarshal(value, &items); err != nil {
		return true
	}
	return len(items) > 0
}

func writeError(w http.ResponseWriter, status int, errType string, message string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	w.Write(converter.BuildErrorResponse(errType, message))
}
