"""Which model backends exist. Ollama is local; the others need the user's API key."""

PROVIDERS = {
    "ollama": {"label": "Ollama (local, free)", "needs_key": False, "default_model": ""},
    "anthropic": {"label": "Anthropic (Claude)", "needs_key": True, "default_model": "claude-opus-5-6"},
    "openai": {"label": "OpenAI (GPT)", "needs_key": True, "default_model": ""},
    "openai_compatible": {"label": "OpenAI-compatible (OpenRouter, Groq, vLLM, ...)", "needs_key": True,
                          "default_model": ""},
}
