package claude

import "fmt"

// Model describes a model name accepted by the proxy and its Claude CLI alias.
type Model struct {
	ID          string
	CLIModel    string
	DisplayName string
}

var supportedModels = []Model{
	{ID: "claude-opus-4", CLIModel: "opus", DisplayName: "Claude Opus 4"},
	{ID: "claude-sonnet-4", CLIModel: "sonnet", DisplayName: "Claude Sonnet 4"},
	{ID: "claude-haiku-4", CLIModel: "haiku", DisplayName: "Claude Haiku 4"},
}

// SupportedModels returns a copy of the models accepted by the proxy.
func SupportedModels() []Model {
	models := make([]Model, len(supportedModels))
	copy(models, supportedModels)
	return models
}

// MapModel translates an Anthropic API model name to a Claude CLI model flag.
func MapModel(apiModel string) (string, error) {
	for _, model := range supportedModels {
		if model.ID == apiModel {
			return model.CLIModel, nil
		}
	}
	return "", fmt.Errorf("unknown model: %s", apiModel)
}
