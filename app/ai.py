from groq import APIConnectionError, APIStatusError, APITimeoutError, AsyncGroq, RateLimitError

from app.config import get_groq_api_key, get_groq_model


class ProviderError(Exception):
    status_code = 502
    detail = "The AI provider could not complete this request. Please try again."

    def __init__(self, detail: str | None = None, status_code: int | None = None):
        self.detail = detail or type(self).detail
        self.status_code = status_code or type(self).status_code
        super().__init__(self.detail)


class ProviderNotConfiguredError(ProviderError):
    status_code = 503
    detail = "Groq is not configured. Add GROQ_API_KEY to your local .env file, then restart the app."


class ProviderRateLimitError(ProviderError):
    status_code = 429
    detail = "The Groq account has reached a request or token limit. Check its current limits and try again later."


async def generate_reply(
    conversation_messages: list[dict[str, str]],
    language: str,
) -> str:
    api_key = get_groq_api_key()
    if not api_key:
        raise ProviderNotConfiguredError

    language_instructions = {
        "hinglish": "Reply naturally in Hinglish, mixing Hindi and English as the user does.",
        "hi-IN": "Reply in natural Hindi. Keep commonly used technical terms in English when helpful.",
        "en-IN": "Reply in clear, natural Indian English.",
        "en-US": "Reply in clear, natural English.",
    }
    instruction = language_instructions.get(language, language_instructions["hinglish"])
    messages = [
        {
            "role": "system",
            "content": (
                "You are CKMHTO.AI, a helpful conversational voice assistant. "
                f"{instruction} Be concise and easy to understand when read aloud. "
                "Do not claim to have performed actions outside this chat."
            ),
        },
        *conversation_messages,
    ]

    try:
        async with AsyncGroq(api_key=api_key, timeout=35.0, max_retries=0) as client:
            completion = await client.chat.completions.create(
                model=get_groq_model(),
                messages=messages,
                max_completion_tokens=1024,
            )
    except RateLimitError as error:
        raise ProviderRateLimitError from error
    except (APITimeoutError, APIConnectionError) as error:
        raise ProviderError(
            "Groq could not be reached. Check the connection and try again."
        ) from error
    except APIStatusError as error:
        if error.status_code == 401:
            raise ProviderError(
                "Groq rejected the configured API key. Check GROQ_API_KEY in .env."
            ) from error
        if error.status_code == 404:
            raise ProviderError(
                "The configured Groq model is unavailable. Check GROQ_MODEL against Groq's current model list."
            ) from error
        raise ProviderError(
            f"Groq returned an error (HTTP {error.status_code}). Check the model, account limits, and try again."
        ) from error

    answer = completion.choices[0].message.content
    if not answer or not answer.strip():
        raise ProviderError("Groq returned an empty response. Please try again.")
    return answer.strip()
