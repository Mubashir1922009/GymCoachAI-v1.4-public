import json
import logging
from collections.abc import Mapping
from datetime import datetime, timezone
from threading import RLock
from typing import Any, Literal

from openai import OpenAI

from config.settings import (
    MODEL_NAME,
    OPENROUTER_API_KEY,
    OPENROUTER_ANSWER_TIMEOUT_SECONDS,
    OPENROUTER_BASE_URL,
    OPENROUTER_MAX_ANSWER_TOKENS,
    TEMPERATURE,
)


_client: OpenAI | None = None
_client_lock = RLock()
_logger = logging.getLogger(__name__)

_PROVIDER_ERROR_EXCEPTIONS: dict[str, str] = {
    "authentication": "ProviderAuthenticationError",
    "permission_denied": "ProviderPermissionError",
    "payment_required": "ProviderPaymentRequiredError",
    "rate_limit_exceeded": "ProviderRateLimitError",
    "provider_overloaded": "ProviderOverloadedError",
    "provider_unavailable": "ProviderUnavailableError",
    "timeout": "ProviderTimeoutError",
    "context_length_exceeded": "ProviderContextLengthError",
    "max_tokens_exceeded": "ProviderTokenLimitError",
    "token_limit_exceeded": "ProviderTokenLimitError",
    "string_too_long": "ProviderInputLimitError",
    "invalid_request": "ProviderInvalidRequestError",
    "invalid_prompt": "ProviderInvalidPromptError",
    "not_found": "ProviderNotFoundError",
    "precondition_failed": "ProviderPreconditionError",
    "payload_too_large": "ProviderPayloadTooLargeError",
    "unprocessable": "ProviderUnprocessableError",
    "content_policy_violation": "ProviderContentPolicyError",
    "refusal": "ProviderRefusalError",
    "server": "ProviderServerError",
    "unmapped": "ProviderUnmappedError",
}

_STRUCTURED_ROUTE_FALLBACK_EXCEPTIONS = frozenset(
    {
        "ProviderOverloadedError",
        "ProviderUnavailableError",
        "ProviderTimeoutError",
        "ProviderServerError",
        "ProviderUnmappedError",
        "IncompleteCompletion",
    }
)
_STRUCTURED_TRANSPORT_FALLBACK_EXCEPTIONS = frozenset(
    {
        "APIConnectionError",
        "APITimeoutError",
    }
)
_PROVIDER_STATUS_EXCEPTIONS: dict[int, str] = {
    400: "ProviderInvalidRequestError",
    401: "ProviderAuthenticationError",
    402: "ProviderPaymentRequiredError",
    403: "ProviderContentPolicyError",
    404: "ProviderNotFoundError",
    408: "ProviderTimeoutError",
    413: "ProviderPayloadTooLargeError",
    422: "ProviderUnprocessableError",
    429: "ProviderRateLimitError",
    500: "ProviderServerError",
    502: "ProviderServerError",
    503: "ProviderUnavailableError",
    504: "ProviderTimeoutError",
}
_NON_FALLBACK_PROVIDER_STATUSES = frozenset(
    {
        400,
        401,
        402,
        403,
        404,
        413,
        422,
        429,
    }
)


LlmFailureCategory = Literal[
    "provider_error",
    "empty_response",
    "invalid_json",
    "schema_error",
    "truncated_response",
]


class LlmJsonError(RuntimeError):
    """
    A typed JSON-completion failure containing safe diagnostic metadata.

    The original provider exception and response body are deliberately not
    retained. This prevents an API response from being exposed later by a UI
    traceback or an exception formatter.
    """

    def __init__(
        self,
        category: LlmFailureCategory,
        message: str,
        *,
        exception_type: str,
        provider_status: int | None = None,
        finish_reason: str | None = None,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.exception_type = exception_type
        self.provider_status = provider_status
        self.finish_reason = finish_reason


def _create_client() -> OpenAI:
    """
    Create the OpenRouter client only when a request is made.

    Keeping client construction lazy lets the rest of the application,
    including offline tests, import safely when no API key is configured.
    """

    if not OPENROUTER_API_KEY:
        raise RuntimeError(
            "OpenRouter is not configured. Add an API key before "
            "requesting an AI-generated response."
        )

    return OpenAI(
        api_key=OPENROUTER_API_KEY,
        base_url=OPENROUTER_BASE_URL,
    )


def _get_client() -> OpenAI:
    """Return the shared client, constructing it on first use."""

    global _client

    with _client_lock:
        if _client is None:
            _client = _create_client()

    return _client


def _parse_json_object_impl(content: str) -> dict[str, Any]:
    """
    Parse one JSON object without exposing model output in error messages.

    OpenRouter is asked for structured JSON, but a model may still wrap the
    object in one Markdown code fence. That single, common wrapper is accepted;
    all other non-JSON output is rejected.
    """

    if not isinstance(content, str) or not content.strip():
        raise LlmJsonError(
            "empty_response",
            "The language model returned an empty JSON response.",
            exception_type="EmptyResponse",
        )

    candidate = content.strip()

    if candidate.startswith("```") and candidate.endswith("```"):
        lines = candidate.splitlines()

        if (
            len(lines) >= 3
            and lines[0].strip().casefold() in {"```", "```json"}
            and lines[-1].strip() == "```"
        ):
            candidate = "\n".join(lines[1:-1]).strip()

    parse_failure: LlmJsonError | None = None
    try:
        parsed = json.loads(candidate)
    except (json.JSONDecodeError, TypeError):
        # Construct the public error here, but raise it only after leaving the
        # active exception handler. ``raise ... from None`` hides a context
        # from display but still retains it on ``__context__``; a
        # JSONDecodeError can retain the complete provider output in ``doc``.
        parse_failure = LlmJsonError(
            "invalid_json",
            "The language model returned invalid JSON.",
            exception_type="JSONDecodeError",
        )
        parsed = None

    if parse_failure is not None:
        raise parse_failure

    if not isinstance(parsed, dict):
        raise LlmJsonError(
            "schema_error",
            "The language model returned JSON that was not an object.",
            exception_type="ResponseShapeError",
        )

    return parsed


def _provider_status(error: Exception) -> int | None:
    """Extract only a numeric provider status, never a response body."""

    status = getattr(error, "status_code", None)
    if not isinstance(status, int):
        response = getattr(error, "response", None)
        status = getattr(response, "status_code", None)

    return status if isinstance(status, int) else None


def _field(value: Any, name: str) -> Any:
    """Read one response field without stringifying provider content."""

    if isinstance(value, Mapping):
        return value.get(name)
    return getattr(value, name, None)


def _in_band_provider_diagnostics(response: Any) -> tuple[str, int | None]:
    """Extract only OpenRouter's stable error type and numeric status."""

    provider_error = _field(response, "error")
    if provider_error is None:
        model_extra = getattr(response, "model_extra", None)
        if isinstance(model_extra, Mapping):
            provider_error = model_extra.get("error")

    status = _field(provider_error, "code")
    if not isinstance(status, int):
        status = None

    metadata = _field(provider_error, "metadata")
    error_type = _field(metadata, "error_type")
    exception_type = (
        _PROVIDER_ERROR_EXCEPTIONS.get(error_type)
        if isinstance(error_type, str)
        else None
    )
    if exception_type is None and status is not None:
        exception_type = _PROVIDER_STATUS_EXCEPTIONS.get(status)

    return exception_type or "IncompleteCompletion", status


def _structured_format_is_unsupported(error: Exception) -> bool:
    """
    Detect a provider's explicit rejection of structured-output parameters.

    This intentionally does not treat authentication, quota, timeout, rate
    limit, or generic server failures as format incompatibility.
    """

    status = _provider_status(error)
    if status not in {400, 404, 422}:
        return False

    message = str(error).casefold()
    if (
        status == 404
        and "no endpoints found that support the provided parameters"
        in message
    ):
        return True

    parameter_name = any(
        marker in message
        for marker in (
            "response_format",
            "response format",
            "json_schema",
            "json schema",
            "structured output",
            "require_parameters",
        )
    )
    explicit_rejection = any(
        marker in message
        for marker in (
            "not supported",
            "unsupported",
            "unrecognized",
            "unknown parameter",
            "invalid parameter",
            "no endpoints found that support",
            "does not support",
        )
    )
    return parameter_name and explicit_rejection


def _structured_route_can_fallback(error: Exception) -> bool:
    """Allow one plain request for explicit incompatibility or transport loss."""

    return (
        _structured_format_is_unsupported(error)
        or type(error).__name__
        in _STRUCTURED_TRANSPORT_FALLBACK_EXCEPTIONS
    )


def _copy_llm_error(error: LlmJsonError) -> LlmJsonError:
    """Copy allowlisted diagnostics without retaining a response traceback."""

    return LlmJsonError(
        error.category,
        str(error),
        exception_type=error.exception_type,
        provider_status=error.provider_status,
        finish_reason=error.finish_reason,
    )


def _discard_exception_details(error: BaseException) -> None:
    """Detach traceback chains that may retain provider response frame locals."""

    error.__traceback__ = None
    error.__cause__ = None
    error.__context__ = None


def _parse_json_object(content: str) -> dict[str, Any]:
    """Parse one object behind a boundary that cannot retain raw text."""

    parse_failure: LlmJsonError | None = None
    try:
        return _parse_json_object_impl(content)
    except LlmJsonError as error:
        parse_failure = _copy_llm_error(error)
        _discard_exception_details(error)

    # These values live in the traceback frame of the public error. Replace
    # them before raising so local-capturing error monitors cannot recover the
    # model response.
    content = ""

    if parse_failure is not None:
        raise parse_failure

    raise AssertionError("JSON parsing failed without a typed error.")


def _completion_content(response: Any) -> str:
    """Extract one complete text choice or raise a typed safe failure."""

    choices = getattr(response, "choices", None)
    if not isinstance(choices, list) or not choices:
        raise LlmJsonError(
            "empty_response",
            "The language model returned no completion choices.",
            exception_type="EmptyChoices",
        )

    choice = choices[0]
    finish_reason_value = getattr(choice, "finish_reason", None)
    known_finish_reasons = {
        "stop",
        "length",
        "max_tokens",
        "content_filter",
        "tool_calls",
        "function_call",
        "error",
    }
    finish_reason = None
    if isinstance(finish_reason_value, str):
        finish_reason = (
            finish_reason_value
            if finish_reason_value in known_finish_reasons
            else "other"
        )

    if finish_reason in {"length", "max_tokens"}:
        raise LlmJsonError(
            "truncated_response",
            "The language model response ended before the JSON was complete.",
            exception_type="TruncatedResponse",
            finish_reason=finish_reason,
        )

    if finish_reason not in {None, "stop"}:
        exception_type = "IncompleteCompletion"
        provider_status = None
        if finish_reason == "error":
            (
                exception_type,
                provider_status,
            ) = _in_band_provider_diagnostics(response)
        raise LlmJsonError(
            "provider_error",
            "The language model did not complete the JSON response normally.",
            exception_type=exception_type,
            provider_status=provider_status,
            finish_reason=finish_reason,
        )

    message = getattr(choice, "message", None)
    content = getattr(message, "content", None)
    if not isinstance(content, str) or not content.strip():
        raise LlmJsonError(
            "empty_response",
            "The language model returned an empty JSON response.",
            exception_type="EmptyResponse",
            finish_reason=finish_reason,
        )

    return content


def _json_response_format(
    json_schema: Mapping[str, Any] | None,
    schema_name: str,
) -> dict[str, Any]:
    """Build either strict JSON Schema mode or legacy JSON-object mode."""

    if json_schema is None:
        return {"type": "json_object"}

    return {
        "type": "json_schema",
        "json_schema": {
            "name": schema_name,
            "strict": True,
            "schema": dict(json_schema),
        },
    }


def _request_json_completion(
    *,
    system_prompt: str,
    user_prompt: str,
    response_format: dict[str, Any] | None,
    max_tokens: int | None,
    require_parameters: bool,
    timeout_seconds: float | None,
    max_retries: int | None,
    reasoning_effort: str | None,
) -> Any:
    """Issue one provider request without interpreting provider error text."""

    request: dict[str, Any] = {
        "model": MODEL_NAME,
        "temperature": 0,
        "messages": [
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ],
    }
    if response_format is not None:
        request["response_format"] = response_format
    if max_tokens is not None:
        request["max_tokens"] = max_tokens
    extra_body: dict[str, Any] = {}
    if require_parameters:
        extra_body["provider"] = {
            "require_parameters": True,
        }
    if reasoning_effort is not None:
        extra_body["reasoning"] = {
            "effort": reasoning_effort,
            "exclude": True,
        }
    if extra_body:
        request["extra_body"] = extra_body

    client = _get_client()
    request_options: dict[str, Any] = {}
    if timeout_seconds is not None:
        request_options["timeout"] = timeout_seconds
    if max_retries is not None:
        request_options["max_retries"] = max_retries
    if request_options:
        client = client.with_options(**request_options)

    return client.chat.completions.create(**request)


def ask_llm(
    system_prompt: str,
    user_prompt: str,
) -> str:
    """Send instructions and a user request to OpenRouter."""

    client = _get_client().with_options(
        timeout=OPENROUTER_ANSWER_TIMEOUT_SECONDS,
        max_retries=0,
    )
    response = client.chat.completions.create(
        model=MODEL_NAME,
        temperature=TEMPERATURE,
        max_tokens=OPENROUTER_MAX_ANSWER_TOKENS,
        messages=[
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ],
    )

    content = response.choices[0].message.content

    if not content:
        raise RuntimeError("The language model returned an empty response.")

    return content.strip()


def _ask_llm_json_impl(
    system_prompt: str,
    user_prompt: str,
    *,
    json_schema: Mapping[str, Any] | None = None,
    schema_name: str = "response",
    max_tokens: int | None = None,
    allow_response_format_fallback: bool = False,
    timeout_seconds: float | None = None,
    max_retries: int | None = None,
    reasoning_effort: str | None = None,
) -> dict[str, Any]:
    """
    Request and parse one JSON object from OpenRouter.

    Existing two-argument callers continue to use JSON-object mode. Callers
    with a schema use strict structured outputs and can explicitly allow one
    normal-completion fallback when a provider rejects that parameter.
    """

    response_format = _json_response_format(json_schema, schema_name)
    require_parameters = json_schema is not None

    provider_failure: LlmJsonError | None = None
    used_plain_fallback = False
    try:
        response = _request_json_completion(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_format=response_format,
            max_tokens=max_tokens,
            require_parameters=require_parameters,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            reasoning_effort=reasoning_effort,
        )
    except Exception as error:
        if (
            json_schema is not None
            and allow_response_format_fallback
            and _structured_route_can_fallback(error)
        ):
            _logger.info(
                "llm_json_format_fallback category=provider_error "
                "exception_type=%s provider_status=%s timestamp=%s",
                type(error).__name__,
                _provider_status(error),
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
            try:
                used_plain_fallback = True
                response = _request_json_completion(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    response_format=None,
                    max_tokens=max_tokens,
                    require_parameters=False,
                    timeout_seconds=timeout_seconds,
                    max_retries=max_retries,
                    reasoning_effort=reasoning_effort,
                )
            except Exception as fallback_error:
                # Raise after the exception handler exits so the safe error
                # does not retain a raw provider exception or response.
                provider_failure = LlmJsonError(
                    "provider_error",
                    "The language model provider request failed.",
                    exception_type=type(fallback_error).__name__,
                    provider_status=_provider_status(fallback_error),
                )
        else:
            provider_failure = LlmJsonError(
                "provider_error",
                "The language model provider request failed.",
                exception_type=type(error).__name__,
                provider_status=_provider_status(error),
            )

    if provider_failure is not None:
        raise provider_failure

    completion_failure: LlmJsonError | None = None
    content = ""
    try:
        content = _completion_content(response)
    except LlmJsonError as error:
        can_retry_without_structured_format = (
            json_schema is not None
            and allow_response_format_fallback
            and not used_plain_fallback
            and error.finish_reason == "error"
            and error.exception_type
            in _STRUCTURED_ROUTE_FALLBACK_EXCEPTIONS
            and error.provider_status
            not in _NON_FALLBACK_PROVIDER_STATUSES
        )
        if can_retry_without_structured_format:
            _logger.info(
                "llm_json_route_fallback category=provider_error "
                "exception_type=%s provider_status=%s timestamp=%s",
                error.exception_type,
                error.provider_status,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
            try:
                fallback_response = _request_json_completion(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    response_format=None,
                    max_tokens=max_tokens,
                    require_parameters=False,
                    timeout_seconds=timeout_seconds,
                    max_retries=max_retries,
                    reasoning_effort=reasoning_effort,
                )
            except Exception as fallback_error:
                completion_failure = LlmJsonError(
                    "provider_error",
                    "The language model provider request failed.",
                    exception_type=type(fallback_error).__name__,
                    provider_status=_provider_status(fallback_error),
                )
            else:
                try:
                    content = _completion_content(fallback_response)
                except LlmJsonError as fallback_content_error:
                    completion_failure = _copy_llm_error(
                        fallback_content_error
                    )
        else:
            completion_failure = _copy_llm_error(error)

    if completion_failure is not None:
        raise completion_failure

    return _parse_json_object(content)


def ask_llm_json(
    system_prompt: str,
    user_prompt: str,
    *,
    json_schema: Mapping[str, Any] | None = None,
    schema_name: str = "response",
    max_tokens: int | None = None,
    allow_response_format_fallback: bool = False,
    timeout_seconds: float | None = None,
    max_retries: int | None = None,
    reasoning_effort: str | None = None,
) -> dict[str, Any]:
    """
    Request one JSON object without retaining prompts or responses on failure.

    The implementation handles provider fallbacks and response validation.
    This public boundary copies only allowlisted diagnostics, detaches the
    internal traceback, and clears caller-provided content before raising.
    """

    public_failure: LlmJsonError | None = None
    try:
        return _ask_llm_json_impl(
            system_prompt,
            user_prompt,
            json_schema=json_schema,
            schema_name=schema_name,
            max_tokens=max_tokens,
            allow_response_format_fallback=allow_response_format_fallback,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            reasoning_effort=reasoning_effort,
        )
    except LlmJsonError as error:
        public_failure = _copy_llm_error(error)
        _discard_exception_details(error)

    system_prompt = ""
    user_prompt = ""
    json_schema = None

    if public_failure is not None:
        raise public_failure

    raise AssertionError("JSON completion failed without a typed error.")


__all__ = [
    "LlmFailureCategory",
    "LlmJsonError",
    "ask_llm",
    "ask_llm_json",
]
