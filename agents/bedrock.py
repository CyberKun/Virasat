"""Disconnected Amazon Bedrock Nova 2 Lite adapter (Strands BedrockModel).

The server does not import this module; it uses agents.local_pipeline. This
adapter is kept for a future run with verified promotional credits. It never
runs automatically: building a model requires VIRASAT_ALLOW_CLOUD=1, and the
check happens before Strands, boto3 or any client is imported.

Every Bedrock request is billed per token. Do not set VIRASAT_ALLOW_CLOUD=1
under the zero-spend budget.
"""
from __future__ import annotations

import os

DEFAULT_MODEL_ID = "us.amazon.nova-2-lite-v1:0"  # US geo inference profile
DEFAULT_REGION = "us-east-1"                     # Nova 2 Lite has no in-Region ID there
MAX_TOKENS = {"observe": 3000, "compose": 3000, "verify": 1500, "assess": 700}


def cloud_allowed() -> bool:
    return os.environ.get("VIRASAT_ALLOW_CLOUD") == "1"


def require_cloud() -> None:
    if not cloud_allowed():
        raise RuntimeError("Cloud inference is disabled. VIRASAT_ALLOW_CLOUD=1 is required for Bedrock.")


def settings() -> dict:
    """Model settings from the environment. Credentials are left to boto3 and never read here."""
    return {
        "model_id": os.environ.get("VIRASAT_BEDROCK_MODEL_ID") or DEFAULT_MODEL_ID,
        "region": os.environ.get("VIRASAT_BEDROCK_REGION") or os.environ.get("AWS_REGION") or DEFAULT_REGION,
    }


def model_factory(role: str):
    require_cloud()
    from botocore.config import Config
    from strands.models import BedrockModel

    cfg = settings()
    return BedrockModel(
        model_id=cfg["model_id"],
        region_name=cfg["region"],
        max_tokens=MAX_TOKENS[role],
        temperature=0.0,
        streaming=False,
        boto_client_config=Config(retries={"max_attempts": 2, "mode": "standard"},
                                  connect_timeout=10, read_timeout=120),
    )


def provider():
    """Strands Agent provider for Bedrock. Fails before any import when cloud is disabled."""
    require_cloud()
    from .strands_provider import StrandsProvider

    return StrandsProvider(model_factory, mode="agent", max_tokens=MAX_TOKENS)
