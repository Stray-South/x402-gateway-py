"""
JSON Schema validation helper for conformance tests.

Uses jsonschema library (dev dependency) to validate against schemas/.
"""

from __future__ import annotations

from typing import Any, Dict

import jsonschema

from x402_gateway.common.schema_loader import load_schema


def validate_against_schema(instance: Dict[str, Any], schema_name: str) -> None:
    """
    Validate a dict against a named JSON schema.

    Raises jsonschema.ValidationError on failure.
    """
    schema = load_schema(schema_name)
    jsonschema.validate(instance=instance, schema=schema)


def is_valid_against_schema(instance: Dict[str, Any], schema_name: str) -> bool:
    """Return True if instance validates against the named schema."""
    try:
        validate_against_schema(instance, schema_name)
        return True
    except jsonschema.ValidationError:
        return False
