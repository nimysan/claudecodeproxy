package claude

import (
	_ "embed"
	"encoding/json"
	"fmt"
	"os"
	"strings"
)

// Model describes a model name accepted by the proxy and its Claude CLI mapping.
type Model struct {
	ID          string `json:"id"`
	CLIModel    string `json:"cli_model"`
	DisplayName string `json:"display_name"`
	Line        string `json:"line"`
	Lifecycle   string `json:"lifecycle"`
}

type modelConfig struct {
	Models []Model `json:"models"`
}

// ModelRegistry is an immutable, validated model configuration.
type ModelRegistry struct {
	models []Model
	byID   map[string]Model
}

//go:embed models.json
var defaultModelsJSON []byte

var defaultModelRegistry = mustParseModelRegistry(defaultModelsJSON)

// LoadModelRegistry loads an external JSON model configuration. An empty path
// uses the embedded default configuration so the binary remains self-contained.
func LoadModelRegistry(path string) (*ModelRegistry, error) {
	if path == "" {
		return defaultModelRegistry, nil
	}
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("reading models config %q: %w", path, err)
	}
	registry, err := parseModelRegistry(data)
	if err != nil {
		return nil, fmt.Errorf("parsing models config %q: %w", path, err)
	}
	return registry, nil
}

// DefaultModelRegistry returns the registry embedded in the binary.
func DefaultModelRegistry() *ModelRegistry {
	return defaultModelRegistry
}

// SupportedModels returns a copy of the configured models.
func (r *ModelRegistry) SupportedModels() []Model {
	models := make([]Model, len(r.models))
	copy(models, r.models)
	return models
}

// MapModel translates an API model name to a Claude CLI model flag.
func (r *ModelRegistry) MapModel(apiModel string) (string, error) {
	model, ok := r.byID[apiModel]
	if !ok {
		return "", fmt.Errorf("unknown model: %s", apiModel)
	}
	return model.CLIModel, nil
}

// SupportedModels returns models from the embedded default registry.
func SupportedModels() []Model {
	return defaultModelRegistry.SupportedModels()
}

// MapModel maps a model through the embedded default registry.
func MapModel(apiModel string) (string, error) {
	return defaultModelRegistry.MapModel(apiModel)
}

func mustParseModelRegistry(data []byte) *ModelRegistry {
	registry, err := parseModelRegistry(data)
	if err != nil {
		panic(err)
	}
	return registry
}

func parseModelRegistry(data []byte) (*ModelRegistry, error) {
	var config modelConfig
	if err := json.Unmarshal(data, &config); err != nil {
		return nil, err
	}
	if len(config.Models) == 0 {
		return nil, fmt.Errorf("models must not be empty")
	}

	models := make([]Model, 0, len(config.Models))
	byID := make(map[string]Model, len(config.Models))
	for index, model := range config.Models {
		model.ID = strings.TrimSpace(model.ID)
		model.CLIModel = strings.TrimSpace(model.CLIModel)
		model.DisplayName = strings.TrimSpace(model.DisplayName)
		model.Line = strings.TrimSpace(model.Line)
		model.Lifecycle = strings.TrimSpace(model.Lifecycle)

		if model.ID == "" {
			return nil, fmt.Errorf("models[%d].id is required", index)
		}
		if model.CLIModel == "" {
			return nil, fmt.Errorf("models[%d].cli_model is required", index)
		}
		if _, exists := byID[model.ID]; exists {
			return nil, fmt.Errorf("duplicate model id %q", model.ID)
		}
		if model.DisplayName == "" {
			model.DisplayName = model.ID
		}
		if model.Lifecycle == "" {
			model.Lifecycle = "active"
		}
		switch model.Lifecycle {
		case "active", "deprecated", "retired":
		default:
			return nil, fmt.Errorf("models[%d].lifecycle must be active, deprecated, or retired", index)
		}

		models = append(models, model)
		byID[model.ID] = model
	}
	return &ModelRegistry{models: models, byID: byID}, nil
}
