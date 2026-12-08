"""Explicit personal-provider construction and credential validation."""

import httpx

from researchmind.providers.groq_provider import GroqProvider
from researchmind.providers.gemini import GeminiProvider

PERSONAL_MODELS = {
    "groq": "openai/gpt-oss-20b",
    "gemini": GeminiProvider.model,
}


def create_personal_provider(provider, key):
    if not key:
        raise ValueError("Personal credential is missing")

    if provider == "groq":
        return GroqProvider(
            key=key,
            model=PERSONAL_MODELS["groq"]
        )

    if provider == "gemini":
        return GeminiProvider(key)

    raise ValueError("Unsupported personal provider")


async def validate_personal_key(provider, key):
    if provider == "groq":
        url = "https://api.groq.com/openai/v1/models"
        headers = {"Authorization": "Bearer " + key}
    elif provider == "gemini":
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + PERSONAL_MODELS["gemini"]
        )
        headers = {"x-goog-api-key": key}
    else:
        raise ValueError("Unsupported personal provider")

    async with httpx.AsyncClient(
        timeout=12,
        trust_env=False,
        follow_redirects=False
    ) as client:
        response = await client.get(url, headers=headers)

        if response.status_code in {400, 401, 403, 404}:
            return False

        response.raise_for_status()
        data = response.json()

    if not isinstance(data, dict):
        raise ValueError("Invalid provider metadata")

    if provider == "groq":
        models = data.get("data")

        if not isinstance(models, list):
            raise ValueError("Invalid provider model list")

        return any(
            item.get("id") == PERSONAL_MODELS["groq"]
            for item in models
            if isinstance(item, dict)
        )

    methods = data.get("supportedGenerationMethods")

    if not isinstance(methods, list):
        raise ValueError("Invalid provider generation methods")

    return (
        data.get("name") == "models/" + PERSONAL_MODELS["gemini"]
        and "generateContent" in methods
    )
