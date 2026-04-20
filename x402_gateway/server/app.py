"""
FastAPI Application Factory.

Creates the gateway server with well-known endpoints
and the cognitive receipt middleware.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import FastAPI, Request

from x402_gateway.gateway.engine import GatewayDependencies
from x402_gateway.server.config import ServerConfig
from x402_gateway.server.middleware import CognitiveReceiptMiddleware
from x402_gateway.server.wellknown import configure as configure_wellknown
from x402_gateway.server.wellknown import router as wellknown_router
from x402_gateway.signing.engine import Signer
from x402_gateway.signing.keys import export_verify_key_jwk


def create_app(
    *,
    signer: Signer,
    pricing_config: Dict[str, Any],
    recipient: str = "",
    config: Optional[ServerConfig] = None,
    deps: Optional[GatewayDependencies] = None,
) -> FastAPI:
    """Create the FastAPI gateway application.

    Args:
        signer: Ed25519 or HMAC signer for receipt signing.
        pricing_config: Pricing config dict (from load_pricing_yaml or fixture).
        recipient: Payment recipient address.
        config: Optional server config (defaults used if absent).
        deps: Optional gateway dependencies (all-healthy if absent).
    """
    if config is None:
        config = ServerConfig()

    app = FastAPI(
        title="x402 Cognitive Receipt Gateway",
        version="0.1.0",
    )

    # Configure well-known endpoints
    jwk_set = _build_jwk_set(signer)
    configure_wellknown(
        jwk_set=jwk_set,
        pricing_config=pricing_config,
    )
    app.include_router(wellknown_router)

    # Create middleware instance
    middleware = CognitiveReceiptMiddleware(
        signer=signer,
        pricing_config=pricing_config,
        recipient=recipient or config.recipient,
        deps=deps or GatewayDependencies(),
        max_request_price=config.max_request_price,
        scheme=config.scheme,
        network=config.network,
    )

    # Health check (must be before catch-all)
    @app.get("/health")
    async def health():
        from x402_gateway.gateway.engine import check_health
        health_deps = deps or GatewayDependencies()
        return check_health(health_deps)

    # Catch-all route: any path that isn't well-known goes through 402 flow
    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    async def gateway_handler(request: Request, path: str):
        return await middleware.handle_request(request)

    return app


def _build_jwk_set(signer: Signer) -> Dict[str, Any]:
    """Build JWK Set from the signer's public key."""
    from x402_gateway.signing.engine import Ed25519Signer

    keys = []
    if isinstance(signer, Ed25519Signer):
        jwk = export_verify_key_jwk(signer.verify_key, key_id=signer.key_id)
        keys.append(jwk)

    return {"keys": keys}
