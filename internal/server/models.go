package server

import (
	"encoding/json"
	"net/http"

	"claudecodeproxy/internal/claude"
)

// ModelsResponse is the Anthropic Models API list response.
type ModelsResponse struct {
	Data    []ModelInfo `json:"data"`
	HasMore bool        `json:"has_more"`
	FirstID string      `json:"first_id"`
	LastID  string      `json:"last_id"`
}

// ModelInfo describes a model name accepted by this proxy.
type ModelInfo struct {
	ID             string  `json:"id"`
	Type           string  `json:"type"`
	DisplayName    string  `json:"display_name"`
	CreatedAt      string  `json:"created_at"`
	Lifecycle      string  `json:"lifecycle"`
	Line           string  `json:"line"`
	Capabilities   any     `json:"capabilities"`
	DeprecatedAt   *string `json:"deprecated_at"`
	RetiresAt      *string `json:"retires_at"`
	MaxInputTokens *int    `json:"max_input_tokens"`
	MaxTokens      *int    `json:"max_tokens"`
}

// ModelsHandler lists the model identifiers that the proxy accepts.
func (s *Server) ModelsHandler(w http.ResponseWriter, r *http.Request) {
	models := claude.SupportedModels()
	data := make([]ModelInfo, 0, len(models))
	for _, model := range models {
		data = append(data, ModelInfo{
			ID:           model.ID,
			Type:         "model",
			DisplayName:  model.DisplayName,
			CreatedAt:    "1970-01-01T00:00:00Z",
			Lifecycle:    "active",
			Line:         model.CLIModel,
			Capabilities: nil,
		})
	}

	response := ModelsResponse{Data: data, HasMore: false}
	if len(data) > 0 {
		response.FirstID = data[0].ID
		response.LastID = data[len(data)-1].ID
	}

	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(response)
}
