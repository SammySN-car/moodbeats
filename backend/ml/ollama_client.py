import requests

from config import settings


def generate_json(prompt: str, options: dict) -> str | None:
    """Run one JSON-mode completion on the configured Ollama model.

    Returns the raw response text, or None when the server answers with a non-200 status.
    Connection errors and timeouts propagate so callers can fall back."""
    resp = requests.post(
        f"{settings.OLLAMA_BASE_URL}/api/generate",
        json={
            "model": settings.OLLAMA_MODEL,
            "prompt": prompt,
            "format": "json",
            "stream": False,
            "options": options,
        },
        timeout=settings.OLLAMA_TIMEOUT_SECONDS,
    )
    if resp.status_code != 200:
        return None
    return resp.json().get("response", "{}")
