"""The browser-use chat model for the configured provider."""
from ..llm import claude
from .types import RunContext


def build(ctx: RunContext):
    if ctx.provider == "anthropic":
        from browser_use import ChatAnthropic
        extra = {}
        # Adaptive thinking also makes browser-use use tool_choice=auto; newer Claude models
        # reject the forced tool choice it sends otherwise.
        if claude.adaptive_thinking(ctx.model):
            extra["thinking"] = {"type": "adaptive"}
        if claude.has_fallback(ctx.model):
            extra.update(betas=[claude.FALLBACK_BETA], fallbacks="default")
        return ChatAnthropic(model=ctx.model, api_key=ctx.api_key, base_url=ctx.base_llm_url or None,
                             timeout=240.0, max_tokens=16000, **extra)
    if ctx.provider in ("openai", "openai_compatible"):
        from browser_use import ChatOpenAI
        return ChatOpenAI(model=ctx.model, api_key=ctx.api_key, base_url=ctx.base_llm_url or None,
                          timeout=240.0, temperature=None, frequency_penalty=None,
                          add_schema_to_system_prompt=ctx.provider == "openai_compatible")
    from .ollama_llm import InlinedSchemaOllama
    return InlinedSchemaOllama(model=ctx.model, host=ctx.ollama_url, timeout=300,
                               ollama_options=ctx.ollama_options)
