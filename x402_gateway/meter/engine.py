"""
OTel gen_ai.* Meter Extractor.

Extracts metering data from OTel span attributes.
Tier 0: input_tokens + output_tokens only.
Tier 1: Tier 0 + model + tool_calls.

Schema: schemas/otel_contract.schema.json
"""

from __future__ import annotations

from typing import Any, Dict


def extract_meter(
    otel_attributes: Dict[str, Any],
    *,
    fallback_source: str = "otel_span",
) -> Dict[str, Any]:
    """
    Extract meter data from OTel gen_ai.* span attributes.

    Returns a meter dict conforming to receipt_v1.schema.json#/properties/meter.
    """
    raw_input = otel_attributes.get("gen_ai.usage.input_tokens", 0)
    raw_output = otel_attributes.get("gen_ai.usage.output_tokens", 0)
    # M6 FIX: Clamp to non-negative to prevent negative price manipulation
    input_tokens = max(0, int(raw_input))
    output_tokens = max(0, int(raw_output))
    model = otel_attributes.get("gen_ai.request.model") or otel_attributes.get("gen_ai.response.model")

    # Count tool calls from span attributes
    tool_calls = 0
    if "gen_ai.tool.call.id" in otel_attributes:
        tool_calls = 1  # Each span represents one tool call

    # Determine tier: Tier 1 requires model identification
    tier = 1 if model else 0

    meter: Dict[str, Any] = {
        "tier": tier,
        "source": fallback_source,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tool_calls": tool_calls,
    }

    if model:
        meter["model"] = model

    return meter
