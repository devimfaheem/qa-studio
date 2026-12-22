"""ChatOllama that sends a schema Ollama can actually enforce.

Ollama's grammar builder doesn't follow `$ref` into `$defs`, so browser-use's AgentOutput
schema (action params live in $defs) went out effectively unconstrained and small models
invented params ({'id': 'email'} instead of {'index': 1}). Inlining the refs fixes that.
"""
import json

from browser_use import ChatOllama


def inline_refs(schema: dict) -> dict:
    defs = schema.get("$defs", {})

    def walk(node, seen: tuple):
        if isinstance(node, dict):
            if "$ref" in node:
                name = node["$ref"].split("/")[-1]
                if name in seen:  # recursive model: leave this ref as-is
                    return node
                return walk(defs[name], seen + (name,))
            return {k: walk(v, seen) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [walk(x, seen) for x in node]
        return node

    if not defs:
        return schema
    flat = walk(schema, ())
    return schema if '"$ref"' in json.dumps(flat) else flat  # recursive: keep $defs intact


class _InlinedFormat:
    """Looks like the pydantic model to ChatOllama: inlined schema out, real model for validation."""

    def __init__(self, model):
        self._model = model

    def model_json_schema(self):
        return inline_refs(self._model.model_json_schema())

    def model_validate_json(self, data):
        return self._model.model_validate_json(data)


class InlinedSchemaOllama(ChatOllama):
    async def ainvoke(self, messages, output_format=None, **kwargs):
        if output_format is not None:
            output_format = _InlinedFormat(output_format)
        return await super().ainvoke(messages, output_format, **kwargs)
