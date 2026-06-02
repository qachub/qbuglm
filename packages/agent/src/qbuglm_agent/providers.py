"""LLM model factory for Strands agents."""

import os
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .config import LLMConfig

from .enums import LLMProvider

# Cache to avoid re-creating boto3 sessions per call
_boto3_session_lock = threading.Lock()
_boto3_sessions: dict[str, object] = {}


def build_model(config: LLMConfig):
    """Build a Strands model from config.

    Anthropic/OpenAI: passes api_key via client_args (read from env var).
    Bedrock: delegates to boto3 credential chain (aws configure, env vars, IAM roles).
    """
    match config.provider:
        case LLMProvider.ANTHROPIC:
            from strands.models.anthropic import AnthropicModel

            client_args: dict = {}
            api_key = os.environ.get("ANTHROPIC_API_KEY")
            if api_key:
                client_args["api_key"] = api_key

            return AnthropicModel(
                model_id=config.get_model_id(),
                max_tokens=config.max_tokens,
                params={"temperature": config.temperature},
                client_args=client_args,
            )
        case LLMProvider.OPENAI:
            from strands.models.openai import OpenAIModel

            client_args: dict = {}
            api_key = os.environ.get("OPENAI_API_KEY")
            if api_key:
                client_args["api_key"] = api_key

            params: dict = {"temperature": config.temperature}
            if config.max_tokens is not None:
                params["max_tokens"] = config.max_tokens

            return OpenAIModel(
                model_id=config.get_model_id(),
                params=params,
                client_args=client_args,
            )
        case LLMProvider.BEDROCK:
            import boto3
            from botocore.config import Config as BotocoreConfig
            from strands.models import BedrockModel

            # Default to "qbuglm" AWS profile; override with AWS_PROFILE env var
            profile = os.environ.get("AWS_PROFILE", "qbuglm")
            with _boto3_session_lock:
                if profile not in _boto3_sessions:
                    _boto3_sessions[profile] = boto3.Session(profile_name=profile)
                session = _boto3_sessions[profile]

            bedrock_kwargs: dict = {
                "model_id": config.get_model_id(),
                "additional_request_fields": {"temperature": config.temperature},
                "boto_session": session,
                "boto_client_config": BotocoreConfig(read_timeout=config.read_timeout or 300),
            }
            if config.max_tokens is not None:
                bedrock_kwargs["max_tokens"] = config.max_tokens

            bedrock_kwargs["streaming"] = config.streaming

            return BedrockModel(**bedrock_kwargs)
