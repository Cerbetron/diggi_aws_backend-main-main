"""Environment and external API configuration."""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
ENV_FILE = PROJECT_ROOT / ".env"

_last_llm_error: str | None = None


def _load_env() -> None:
    """Load .env from project root; override stale shell variables."""
    if ENV_FILE.is_file():
        load_dotenv(ENV_FILE, override=True)
    else:
        load_dotenv(override=True)


def _clean(value: str | None) -> str:
    if not value:
        return ""
    return value.strip().strip('"').strip("'")


def get_settings() -> dict:
    """Read current settings from .env (call on each request / health check)."""
    _load_env()
    return {
        "SERP_API_KEY": _clean(os.getenv("SERP_API_KEY")),
        "GROQ_API_KEY": _clean(os.getenv("GROQ_API_KEY")),
        "GROQ_MODEL": _clean(os.getenv("GROQ_MODEL")) or "llama-3.3-70b-versatile",
        "GROQ_SUGGESTIONS_MODEL": _clean(os.getenv("GROQ_SUGGESTIONS_MODEL"))
        or "llama-3.3-70b-versatile",
    }


# Initial load for imports; use get_settings() for fresh values
_load_env()
_settings = get_settings()
SERP_API_KEY = _settings["SERP_API_KEY"]
GROQ_API_KEY = _settings["GROQ_API_KEY"]
GROQ_MODEL = _settings["GROQ_MODEL"]
GROQ_SUGGESTIONS_MODEL = _settings["GROQ_SUGGESTIONS_MODEL"]


def set_last_llm_error(message: str | None) -> None:
    global _last_llm_error
    _last_llm_error = message


def get_last_llm_error() -> str | None:
    return _last_llm_error


def check_groq_api() -> tuple[bool, str]:
    """Verify Groq API key (always reads latest .env)."""
    settings = get_settings()
    api_key = settings["GROQ_API_KEY"]
    model = settings["GROQ_SUGGESTIONS_MODEL"]

    if not api_key:
        return False, (
            "GROQ_API_KEY is missing. Add a valid key from https://console.groq.com "
            "to your .env file and restart the server."
        )
    if not api_key.startswith("gsk_"):
        return False, (
            "GROQ_API_KEY does not look valid (expected to start with gsk_). "
            "Check your .env file and restart the server."
        )

    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")
    try:
        client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=5,
        )
        return True, ""
    except Exception as e:
        err = str(e).lower()
        if "401" in err or "invalid_api_key" in err or "invalid api key" in err:
            return False, (
                "Groq API key is invalid or expired. Create a new key at "
                "https://console.groq.com/keys , update GROQ_API_KEY in .env, "
                "then restart: uvicorn api.index:app --reload"
            )
        return False, f"Groq API error: {e}"
