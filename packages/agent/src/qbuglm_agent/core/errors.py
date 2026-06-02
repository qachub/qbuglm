"""Transient error classification for LLM provider calls."""

TRANSIENT_ERROR_CODES = {
    "internalServerException",
    "serviceUnavailableException",
    "throttlingException",
    "modelTimeoutException",
}


def is_transient_error(exc: Exception) -> bool:
    """Check if an exception is a transient Bedrock/boto error worth retrying."""
    try:
        from botocore.exceptions import (
            ClientError,
            ConnectTimeoutError,
            EndpointConnectionError,
            ReadTimeoutError,
        )
    except ImportError:
        return False
    if isinstance(exc, (ReadTimeoutError, ConnectTimeoutError, EndpointConnectionError)):
        return True
    if isinstance(exc, ClientError):
        code = exc.response.get("Error", {}).get("Code", "")
        return code in TRANSIENT_ERROR_CODES
    # Strands may wrap the error; check the cause chain
    cause = exc.__cause__ or exc.__context__
    if cause is not None:
        return is_transient_error(cause)
    return False
