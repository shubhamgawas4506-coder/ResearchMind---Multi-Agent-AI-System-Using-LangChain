"""Shared provider selection and failure classification."""

import os

import httpx

from researchmind.gateway.admission import ProviderBudgetExhausted
from researchmind.providers.groq_provider import is_rate_limit
from researchmind.providers.response import InvalidModelResponse


def provider_status(exc):
    status = getattr(exc, "status_code", None)

    if status is None:
        status = getattr(
            getattr(exc, "response", None),
            "status_code",
            None
        )

    return status


def classify_failure(exc):
    if isinstance(exc, ProviderBudgetExhausted):
        return "budget"

    status = provider_status(exc)

    if status == 429 or is_rate_limit(exc):
        return "rate_limit"

    if status in {401, 403, 404}:
        return "configuration"

    if status in {500, 502, 503, 504}:
        return "upstream"

    if isinstance(exc, (
        httpx.TransportError,
        TimeoutError,
        ConnectionError
    )):
        return "transport"

    if isinstance(exc, InvalidModelResponse):
        return "response"

    return "unexpected"


def recoverable_failure(exc, allow_configuration=False):
    kind = classify_failure(exc)

    if kind == "configuration":
        return allow_configuration

    return kind in {
        "budget",
        "rate_limit",
        "upstream",
        "transport",
        "response"
    }


def ordered_candidates(
    providers,
    preferred=None,
    primary=None,
    allow_fallback=True
):
    if not allow_fallback:
        return [preferred] if preferred in providers else []

    candidates = [
        preferred,
        primary,
        *providers.keys()
    ]

    return [
        name for name in dict.fromkeys(candidates)
        if name is not None and name in providers
    ]


# Preferences, not measured provider quality rankings.
DEFAULT_TASK_ROUTES = {
    "planning": "groq",
    "writing": "gemini",
    "review": "groq",
    "revision": "gemini",
    "general": "groq"
}


def task_routes(providers, primary, overrides=None):
    """Resolve preferences using only already eligible providers."""

    overrides = overrides or {}

    if os.getenv("RESEARCH_TASK_ROUTING_ENABLED", "0") != "1":
        return dict(overrides)

    routes = {}

    for task, default in DEFAULT_TASK_ROUTES.items():
        configured = os.getenv(
            "RESEARCH_ROUTE_" + task.upper(),
            default
        ).strip().lower()

        # Never override demo or explicitly local execution.
        if primary != "groq":
            routes[task] = primary
            continue

        # Automatic routing cannot select personal credentials.
        if configured not in {
            "groq", "gemini", "openrouter"
        }:
            configured = primary

        routes[task] = (
            configured
            if configured in providers
            else primary
        )

    # Explicit constructor routes retain precedence.
    routes.update(overrides)

    return routes
