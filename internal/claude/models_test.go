package claude

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestMapModel(t *testing.T) {
	tests := []struct {
		input   string
		want    string
		wantErr bool
	}{
		{"claude-fable-5-2", "claude-fable-5-2", false},
		{"claude-mythos-5-2", "claude-mythos-5-2", false},
		{"claude-opus-5-5", "claude-opus-5-5", false},
		{"claude-sonnet-5-5", "claude-sonnet-5-5", false},
		{"claude-haiku-5-5", "claude-haiku-5-5", false},
		{"claude-sonnet-4", "sonnet", false},
		{"claude-opus-4", "opus", false},
		{"claude-haiku-4", "haiku", false},
		{"gpt-4", "", true},
		{"", "", true},
	}

	for _, tt := range tests {
		got, err := MapModel(tt.input)
		if (err != nil) != tt.wantErr {
			t.Errorf("MapModel(%q) error = %v, wantErr %v", tt.input, err, tt.wantErr)
			continue
		}
		if got != tt.want {
			t.Errorf("MapModel(%q) = %q, want %q", tt.input, got, tt.want)
		}
	}
}

func TestDefaultModelRegistry(t *testing.T) {
	models := DefaultModelRegistry().SupportedModels()
	if len(models) != 21 {
		t.Fatalf("expected 21 configured models, got %d", len(models))
	}
	if models[0].ID != "claude-fable-5-2" {
		t.Fatalf("expected first model to be claude-fable-5-2, got %q", models[0].ID)
	}
	if models[0].Lifecycle != "active" || models[0].Line != "fable" {
		t.Fatalf("unexpected first model metadata: %+v", models[0])
	}
}

func TestLoadModelRegistry_ExternalConfig(t *testing.T) {
	path := filepath.Join(t.TempDir(), "models.json")
	data := `{"models":[{"id":"custom-model","cli_model":"custom-cli","line":"custom"}]}`
	if err := os.WriteFile(path, []byte(data), 0o600); err != nil {
		t.Fatal(err)
	}

	registry, err := LoadModelRegistry(path)
	if err != nil {
		t.Fatal(err)
	}
	got, err := registry.MapModel("custom-model")
	if err != nil {
		t.Fatal(err)
	}
	if got != "custom-cli" {
		t.Fatalf("expected custom-cli, got %q", got)
	}
	models := registry.SupportedModels()
	if models[0].DisplayName != "custom-model" || models[0].Lifecycle != "active" {
		t.Fatalf("expected default metadata, got %+v", models[0])
	}
}

func TestParseModelRegistry_RejectsDuplicates(t *testing.T) {
	data := []byte(`{"models":[{"id":"same","cli_model":"one"},{"id":"same","cli_model":"two"}]}`)
	_, err := parseModelRegistry(data)
	if err == nil || !strings.Contains(err.Error(), "duplicate model id") {
		t.Fatalf("expected duplicate model error, got %v", err)
	}
}
