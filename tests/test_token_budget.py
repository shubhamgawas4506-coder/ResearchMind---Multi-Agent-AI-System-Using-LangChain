
import asyncio
from concurrent.futures import ThreadPoolExecutor

import mongomock
import pytest

from researchmind.gateway.admission import (
    ProviderAdmission,
    ProviderBudgetExhausted
)
from researchmind.providers.token_budget import (
    estimate_tokens,
    reserve_generation
)


@pytest.fixture
def admission(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_TOKEN_BUDGET_ENABLED", "1"
    )
    monkeypatch.setenv(
        "RESEARCH_GROQ_DAILY_TOKENS", "1000"
    )
    monkeypatch.setenv(
        "RESEARCH_GROQ_DAILY_CALLS", "100"
    )
    return ProviderAdmission(
        mongomock.MongoClient().test.budgets
    )


def test_estimate_includes_output():
    messages = [{"role": "user", "content": "Hello"}]
    assert estimate_tokens(messages, 3000) > 3000


def test_longer_prompt_reserves_more():
    short = [{"role": "user", "content": "Hi"}]
    long = [{"role": "user", "content": "Hi" * 100}]

    assert estimate_tokens(long, 100) > estimate_tokens(short, 100)


def test_unicode_estimation():
    ascii_messages = [{"role": "user", "content": "a"}]
    unicode_messages = [{"role": "user", "content": "\u6f22"}]

    assert (
        estimate_tokens(unicode_messages, 100)
        > estimate_tokens(ascii_messages, 100)
    )


@pytest.mark.parametrize("output", [0, -1, True])
def test_invalid_output_allowance(output):
    with pytest.raises(ValueError):
        estimate_tokens([], output)


def test_exact_budget_boundary(admission):
    key = admission.reserve("groq", 1000)
    row = admission.collection.find_one({"_id": key})

    assert row["reserved_tokens"] == 1000
    assert row["attempts"] == 1


def test_budget_exhaustion(admission):
    admission.reserve("groq", 700)

    with pytest.raises(ProviderBudgetExhausted):
        admission.reserve("groq", 301)


def test_rejected_request_not_counted(admission):
    key = admission.reserve("groq", 900)

    with pytest.raises(ProviderBudgetExhausted):
        admission.reserve("groq", 101)

    row = admission.collection.find_one({"_id": key})

    assert row["attempts"] == 1
    assert row["reserved_tokens"] == 900


def test_oversized_request(admission):
    with pytest.raises(ProviderBudgetExhausted):
        admission.reserve("groq", 1001)


def test_missing_estimate_fails_closed(admission):
    with pytest.raises(ProviderBudgetExhausted):
        admission.reserve("groq")


def test_provider_isolation(admission):
    admission.reserve("groq", 1000)

    key = admission.reserve("gemini", 500)

    assert key.startswith("gemini:")


def test_tavily_unchanged(admission):
    key = admission.reserve("tavily")

    assert key.startswith("tavily:")


def test_disabled_token_budget(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_TOKEN_BUDGET_ENABLED", "0"
    )

    store = ProviderAdmission(
        mongomock.MongoClient().test.budgets
    )

    assert store.reserve("groq").startswith("groq:")


def test_persistent_budget(admission):
    admission.reserve("groq", 1000)

    restarted = ProviderAdmission(admission.collection)

    with pytest.raises(ProviderBudgetExhausted):
        restarted.reserve("groq", 1)


def test_concurrent_reservations(admission):
    def attempt(_):
        try:
            admission.reserve("groq", 100)
            return True
        except ProviderBudgetExhausted:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(30)))

    assert sum(results) == 10

    row = admission.collection.find_one(
        {"provider": "groq"}
    )

    assert row["reserved_tokens"] == 1000
    assert row["attempts"] == 10


def test_reported_usage_separate(admission):
    key = admission.reserve("groq", 500)

    asyncio.run(
        admission.record_tokens(key, 100, 50)
    )

    row = admission.collection.find_one({"_id": key})

    assert row["reserved_tokens"] == 500
    assert row["reported_input_tokens"] == 100
    assert row["reported_output_tokens"] == 50


def test_generation_reservation(admission):
    messages = [{"role": "user", "content": "Hello"}]

    key = asyncio.run(
        reserve_generation(
            admission, "groq", messages, 100
        )
    )

    row = admission.collection.find_one({"_id": key})

    assert row["reserved_tokens"] == estimate_tokens(
        messages, 100
    )


def test_personal_provider_without_admission():
    assert asyncio.run(
        reserve_generation(None, "openrouter", [], 100)
    ) is None


def test_legacy_document_fails_closed(admission):
    key = admission.reserve("groq", 100)

    admission.collection.update_one(
        {"_id": key},
        {"$unset": {"reserved_tokens": ""}}
    )

    with pytest.raises(ProviderBudgetExhausted):
        admission.reserve("groq", 100)


def test_request_limit_still_enforced(
    monkeypatch, admission
):
    monkeypatch.setenv(
        "RESEARCH_GROQ_DAILY_CALLS", "1"
    )

    store = ProviderAdmission(admission.collection)

    store.reserve("groq", 100)

    with pytest.raises(ProviderBudgetExhausted):
        store.reserve("groq", 100)
