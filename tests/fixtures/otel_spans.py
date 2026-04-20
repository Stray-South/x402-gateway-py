"""Synthetic OTel gen_ai.* span attribute fixtures."""

TIER_0_SPAN = {
    "gen_ai.usage.input_tokens": 1000,
    "gen_ai.usage.output_tokens": 500,
}

TIER_1_SPAN = {
    "gen_ai.usage.input_tokens": 1000,
    "gen_ai.usage.output_tokens": 500,
    "gen_ai.request.model": "claude-sonnet-4-20250514",
    "gen_ai.response.model": "claude-sonnet-4-20250514",
    "gen_ai.operation.name": "chat",
    "gen_ai.provider.name": "anthropic",
}

EMPTY_SPAN = {}

TIER_1_SPAN_WITH_TOOLS = {
    "gen_ai.usage.input_tokens": 2000,
    "gen_ai.usage.output_tokens": 800,
    "gen_ai.request.model": "gpt-4o",
    "gen_ai.response.model": "gpt-4o-2024-08-06",
    "gen_ai.operation.name": "chat",
    "gen_ai.provider.name": "openai",
    "gen_ai.tool.call.id": "call_abc123",
}
