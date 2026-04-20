"""
Load JSON schemas from the schemas/ directory.

Used by tests and runtime validation.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

__all__ = ["load_schema", "SCHEMA_DIR"]

SCHEMA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "schemas",
)


def load_schema(name: str) -> Dict[str, Any]:
    """Load a JSON schema by filename from the schemas/ directory.

    H5 FIX: Validates resolved path stays within SCHEMA_DIR to prevent
    path traversal attacks (e.g., name="../../etc/passwd").
    """
    path = os.path.realpath(os.path.join(SCHEMA_DIR, name))
    schema_dir_real = os.path.realpath(SCHEMA_DIR)
    if not path.startswith(schema_dir_real + os.sep) and path != schema_dir_real:
        raise ValueError(f"Schema path escapes schemas directory: {name!r}")
    with open(path, "r") as f:
        return json.load(f)
