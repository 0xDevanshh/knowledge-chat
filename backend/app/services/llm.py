import math

import groq
from groq import Groq

from app.core.config import settings

_client = Groq(api_key=settings.groq_api_key, max_retries=settings.llm_max_retries)

_RATE_LIMIT_CODES = {"rate_limit_exceeded", "insufficient_quota", "quota_exceeded"}


class LLMRateLimitError(Exception):
    """The LLM provider refused the call because a rate limit or usage quota
    was reached. Carries only the Retry-After hint, never the provider's
    error body (which names the account and its limits)."""

    def __init__(self, retry_after: int | None = None):
        super().__init__("LLM rate limit or quota reached")
        self.retry_after = retry_after


def _retry_after_seconds(err: groq.APIStatusError) -> int | None:
    try:
        value = err.response.headers.get("retry-after")
        seconds = math.ceil(float(value)) if value is not None else None
    except (AttributeError, TypeError, ValueError):
        return None
    return seconds if seconds is not None and seconds >= 0 else None


def _is_rate_limit(err: groq.APIStatusError) -> bool:
    if isinstance(err, groq.RateLimitError) or err.status_code == 429:
        return True
    body = err.body if isinstance(err.body, dict) else {}
    detail = body.get("error", body)
    code = detail.get("code") if isinstance(detail, dict) else None
    return code in _RATE_LIMIT_CODES


def _request_options(model: str, temperature: float | None) -> dict:
    options: dict = {"max_completion_tokens": settings.llm_max_tokens}
    if temperature is not None:
        options["temperature"] = temperature
    # Only gpt-oss models accept reasoning_effort; others reject the parameter.
    if settings.llm_reasoning_effort and model.startswith("openai/gpt-oss"):
        options["reasoning_effort"] = settings.llm_reasoning_effort
    return options


def chat_completion(
    system_prompt: str,
    user_prompt: str,
    temperature: float | None = None,
    *,
    fast: bool = False,
) -> str:
    """One chat completion. `fast` uses the smaller model, for short
    classification-style calls whose output is a label or a little JSON."""
    model = settings.groq_fast_model if fast else settings.groq_model
    kwargs = _request_options(model, temperature)

    try:
        response = _client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            **kwargs,
        )
    except groq.APIStatusError as e:
        if _is_rate_limit(e):
            # `from None`: the original exception's message is the full error body.
            raise LLMRateLimitError(_retry_after_seconds(e)) from None
        raise

    return response.choices[0].message.content or ""


# # from openai import OpenAI

# # from app.core.config import settings

# # _client = OpenAI(api_key=settings.openai_api_key)


# def chat_completion(system_prompt: str, user_prompt: str, temperature: float | None = None) -> str:
#     kwargs = {} if temperature is None else {"temperature": temperature}
#     response = _client.chat.completions.create(
#         model=settings.openai_model,
#         messages=[
#             {"role": "system", "content": system_prompt},
#             {"role": "user", "content": user_prompt},
#         ],
#         **kwargs,
#     )
#     return response.choices[0].message.content or ""
