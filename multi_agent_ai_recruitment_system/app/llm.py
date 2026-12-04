import requests
from .config import settings

def ask_llm(prompt: str) -> str | None:
    if settings.llm_provider.lower() != "ollama":
        return None
    try:
        response = requests.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/generate",
            json={"model": settings.ollama_model, "prompt": prompt, "stream": False},
            timeout=90,
        )
        response.raise_for_status()
        return response.json().get("response", "").strip() or None
    except Exception:
        return None
