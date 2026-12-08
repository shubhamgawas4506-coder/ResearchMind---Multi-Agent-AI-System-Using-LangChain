
import asyncio

import httpx
import pytest

from researchmind.gateway.policy import (
    provider_status,
    classify_failure,
    recoverable_failure,
    ordered_candidates
)
from researchmind.gateway.admission import ProviderBudgetExhausted
from researchmind.gateway.router import ModelGateway, GatewayUnavailable
from researchmind.gateway.chat import ChatGateway
from researchmind.providers.response import InvalidModelResponse


def http_error(status):
    request = httpx.Request(
        "POST", "https://example.com/test"
    )
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError(
        "Synthetic provider error",
        request=request,
        response=response
    )


@pytest.mark.parametrize("status,expected", [
    (429, "rate_limit"),
    (401, "configuration"),
    (403, "configuration"),
    (404, "configuration"),
    (500, "upstream"),
    (502, "upstream"),
    (503, "upstream"),
    (504, "upstream"),
    (400, "unexpected")
])
def test_http_failure_classification(status, expected):
    error = http_error(status)
    assert provider_status(error) == status
    assert classify_failure(error) == expected


@pytest.mark.parametrize("error,expected", [
    (ProviderBudgetExhausted("Limit"), "budget"),
    (InvalidModelResponse("Empty"), "response"),
    (TimeoutError(), "transport"),
    (ConnectionError(), "transport"),
    (httpx.ConnectError("Offline"), "transport"),
    (RuntimeError("Unexpected"), "unexpected")
])
def test_exception_classification(error, expected):
    assert classify_failure(error) == expected


def test_configuration_failure_policy():
    error = http_error(401)
    assert not recoverable_failure(error)
    assert recoverable_failure(
        error, allow_configuration=True
    )


def test_candidate_order():
    providers = {
        "groq": object(),
        "gemini": object(),
        "openrouter": object()
    }

    assert ordered_candidates(
        providers,
        preferred="gemini",
        primary="groq"
    ) == ["gemini", "groq", "openrouter"]


def test_missing_preferred_provider():
    providers = {"groq": object()}

    assert ordered_candidates(
        providers, preferred="missing"
    ) == ["groq"]


def test_explicit_provider_selection():
    providers = {
        "groq": object(),
        "gemini": object()
    }

    assert ordered_candidates(
        providers,
        preferred="gemini",
        allow_fallback=False
    ) == ["gemini"]

    assert ordered_candidates(
        providers,
        preferred="missing",
        allow_fallback=False
    ) == []


class FailedProvider:
    async def generate(self, system, prompt):
        raise http_error(429)

    async def stream(self, messages):
        raise http_error(429)
        yield ""


class SuccessfulProvider:
    async def generate(self, system, prompt):
        return "Success"

    async def stream(self, messages):
        yield "Success"


class InterruptedProvider:
    async def stream(self, messages):
        yield "Partial answer"
        raise http_error(503)


def test_research_shared_policy():
    gateway = ModelGateway({
        "groq": FailedProvider(),
        "gemini": SuccessfulProvider()
    }, max_attempts=2)

    assert asyncio.run(
        gateway.generate("system", "prompt")
    ) == "Success"


def test_chat_auto_fallback():
    gateway = ChatGateway({
        "groq": FailedProvider(),
        "gemini": SuccessfulProvider()
    })

    async def collect():
        return [
            item async for item in gateway.stream(
                "auto", []
            )
        ]

    assert asyncio.run(collect()) == [
        ("gemini", "Success")
    ]


def test_chat_explicit_model_no_fallback():
    gateway = ChatGateway({
        "groq": FailedProvider(),
        "gemini": SuccessfulProvider()
    })

    async def collect():
        return [
            item async for item in gateway.stream(
                "groq", []
            )
        ]

    with pytest.raises(GatewayUnavailable):
        asyncio.run(collect())


def test_no_fallback_after_partial_output():
    gateway = ChatGateway({
        "groq": InterruptedProvider(),
        "gemini": SuccessfulProvider()
    })

    received = []

    async def collect():
        async for item in gateway.stream("auto", []):
            received.append(item)

    with pytest.raises(GatewayUnavailable):
        asyncio.run(collect())

    assert received == [
        ("groq", "Partial answer")
    ]
