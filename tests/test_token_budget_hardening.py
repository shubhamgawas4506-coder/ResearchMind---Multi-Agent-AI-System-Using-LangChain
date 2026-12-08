import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import mongomock
import pytest

from researchmind.gateway.admission import (
    ProviderAdmission,
    ProviderBudgetExhausted
)


@pytest.fixture
def budgets(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_TOKEN_BUDGET_ENABLED", "1"
    )
    monkeypatch.setenv(
        "RESEARCH_GROQ_DAILY_TOKENS", "1000"
    )
    monkeypatch.setenv(
        "RESEARCH_GROQ_DAILY_CALLS", "100"
    )

    collection = mongomock.MongoClient().test.budgets

    return ProviderAdmission(collection)


def disabled_instance(monkeypatch, budgets):
    monkeypatch.setenv(
        "RESEARCH_TOKEN_BUDGET_ENABLED", "0"
    )

    return ProviderAdmission(budgets.collection)


def test_disabled_calls_are_tracked(monkeypatch, budgets):
    disabled = disabled_instance(monkeypatch, budgets)

    key = disabled.reserve("groq")

    row = budgets.collection.find_one({"_id": key})

    assert row["attempts"] == 1
    assert row["unaccounted_attempts"] == 1
    assert row["accounted_attempts"] == 0


def test_enabled_calls_are_tracked(budgets):
    key = budgets.reserve("groq", 100)

    row = budgets.collection.find_one({"_id": key})

    assert row["attempts"] == 1
    assert row["accounted_attempts"] == 1
    assert row["unaccounted_attempts"] == 0
    assert row["reserved_tokens"] == 100


def test_midday_activation_fails_closed(monkeypatch, budgets):
    disabled = disabled_instance(monkeypatch, budgets)
    disabled.reserve("groq")

    monkeypatch.setenv(
        "RESEARCH_TOKEN_BUDGET_ENABLED", "1"
    )

    restarted = ProviderAdmission(budgets.collection)

    with pytest.raises(ProviderBudgetExhausted):
        restarted.reserve("groq", 100)


def test_disable_then_reenable_fails_closed(
    monkeypatch, budgets
):
    budgets.reserve("groq", 100)

    disabled = disabled_instance(monkeypatch, budgets)
    disabled.reserve("groq")

    monkeypatch.setenv(
        "RESEARCH_TOKEN_BUDGET_ENABLED", "1"
    )

    restarted = ProviderAdmission(budgets.collection)

    with pytest.raises(ProviderBudgetExhausted):
        restarted.reserve("groq", 100)


def test_switch_without_unaccounted_calls_is_safe(
    monkeypatch, budgets
):
    budgets.reserve("groq", 100)

    disabled_instance(monkeypatch, budgets)

    monkeypatch.setenv(
        "RESEARCH_TOKEN_BUDGET_ENABLED", "1"
    )

    restarted = ProviderAdmission(budgets.collection)
    key = restarted.reserve("groq", 100)

    row = budgets.collection.find_one({"_id": key})

    assert row["reserved_tokens"] == 200
    assert row["accounted_attempts"] == 2


@pytest.mark.parametrize("field", [
    "accounted_attempts",
    "unaccounted_attempts",
    "reported_total_tokens",
    "reserved_tokens"
])
def test_incomplete_legacy_accounting_rejected(
    budgets, field
):
    key = budgets.reserve("groq", 100)

    budgets.collection.update_one(
        {"_id": key},
        {"$unset": {field: ""}}
    )

    with pytest.raises(ProviderBudgetExhausted):
        budgets.reserve("groq", 100)


def test_inconsistent_attempt_count_rejected(budgets):
    key = budgets.reserve("groq", 100)

    budgets.collection.update_one(
        {"_id": key},
        {"$inc": {"attempts": 1}}
    )

    with pytest.raises(ProviderBudgetExhausted):
        budgets.reserve("groq", 100)


def test_reported_total_tokens_accumulate(budgets):
    key = budgets.reserve("groq", 500)

    asyncio.run(budgets.record_tokens(key, 100, 50))
    asyncio.run(budgets.record_tokens(key, 200, 100))

    row = budgets.collection.find_one({"_id": key})

    assert row["reported_total_tokens"] == 450
    assert row["reserved_tokens"] == 500


def test_reported_usage_can_block_next_request(budgets):
    key = budgets.reserve("groq", 100)

    asyncio.run(
        budgets.record_tokens(key, 800, 150)
    )

    with pytest.raises(ProviderBudgetExhausted):
        budgets.reserve("groq", 100)


def test_reported_usage_exact_boundary(budgets):
    key = budgets.reserve("groq", 100)

    asyncio.run(
        budgets.record_tokens(key, 800, 100)
    )

    assert budgets.reserve("groq", 100) == key


def test_invalid_usage_does_not_modify_total(budgets):
    key = budgets.reserve("groq", 100)

    asyncio.run(
        budgets.record_tokens(key, -1, 50)
    )

    row = budgets.collection.find_one({"_id": key})

    assert row["reported_total_tokens"] == 0


def test_concurrent_accounted_attempts(budgets):
    def attempt(_):
        try:
            budgets.reserve("groq", 100)
            return True
        except ProviderBudgetExhausted:
            return False

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(attempt, range(40)))

    assert sum(results) == 10

    row = budgets.collection.find_one(
        {"provider": "groq"}
    )

    assert row["attempts"] == 10
    assert row["accounted_attempts"] == 10
    assert row["unaccounted_attempts"] == 0
    assert row["reserved_tokens"] == 1000


def test_mixed_configuration_instances(
    monkeypatch, budgets
):
    disabled = disabled_instance(monkeypatch, budgets)

    def attempt(index):
        if index % 2:
            disabled.reserve("groq")
        else:
            try:
                budgets.reserve("groq", 100)
            except ProviderBudgetExhausted:
                pass

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(attempt, range(20)))

    row = budgets.collection.find_one(
        {"provider": "groq"}
    )

    assert row["unaccounted_attempts"] == 10

    assert row["attempts"] == (
        row["accounted_attempts"]
        + row["unaccounted_attempts"]
    )

    with pytest.raises(ProviderBudgetExhausted):
        budgets.reserve("groq", 1)


def test_unaccounted_provider_does_not_block_others(
    monkeypatch, budgets
):
    disabled = disabled_instance(monkeypatch, budgets)
    disabled.reserve("groq")

    assert budgets.reserve(
        "gemini", 100
    ).startswith("gemini:")


def test_tavily_accounting_unchanged(budgets):
    key = budgets.reserve("tavily")

    row = budgets.collection.find_one({"_id": key})

    assert row["attempts"] == 1
    assert row["unaccounted_attempts"] == 0
    assert row["accounted_attempts"] == 0


def test_previous_period_does_not_block_today(budgets):
    budgets.collection.insert_one({
        "_id": "groq:2000-01-01",
        "provider": "groq",
        "period": "2000-01-01",
        "attempts": 100,
        "reserved_tokens": 0,
        "unaccounted_attempts": 100
    })

    key = budgets.reserve("groq", 100)

    assert key == (
        "groq:" + datetime.now(timezone.utc).strftime(
            "%Y-%m-%d"
        )
    )
