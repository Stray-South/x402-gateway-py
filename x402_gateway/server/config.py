"""
Server Configuration.

Pydantic model for the gateway server config.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

from pydantic import BaseModel, field_validator


class ServerConfig(BaseModel):
    """Configuration for the x402 gateway server."""

    upstream_url: str = ""
    pricing_config_path: str = "pricing.yaml"
    signing_key_path: Optional[str] = None
    recipient: str = ""
    port: int = 8402
    # H7 FIX: Default to localhost only. Use "0.0.0.0" explicitly to bind all interfaces.
    host: str = "127.0.0.1"
    max_request_price: str = "10.00000000"
    scheme: str = "exact"
    network: str = "eip155:8453"

    @field_validator("max_request_price")
    @classmethod
    def validate_max_request_price(cls, v: str) -> str:
        """Validate that max_request_price is a valid positive decimal string."""
        try:
            d = Decimal(v)
        except (InvalidOperation, ValueError) as e:
            raise ValueError(f"max_request_price must be a valid decimal: {e}")
        if not d.is_finite() or d < 0:
            raise ValueError(f"max_request_price must be a finite non-negative number, got {v!r}")
        return v
