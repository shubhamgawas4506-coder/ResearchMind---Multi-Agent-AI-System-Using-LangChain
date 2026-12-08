import base64

import mongomock
import pytest

from researchmind.auth.store import AuthStore
from researchmind.auth.mongo_store import MongoAuthStore
from researchmind.chat.credentials import (
    CredentialError,
    CredentialVault,
    MongoCredentials,
    SQLiteCredentials,
    create_vault,
)

MASTER = base64.urlsafe_b64encode(b"x" * 32).decode()
PROVIDERS = ("openrouter", "groq", "gemini")


@pytest.fixture(params=["sqlite", "mongo"])
def backend(request, tmp_path):
    if request.param == "sqlite":
        auth = AuthStore(tmp_path / "credentials.db")
        storage = SQLiteCredentials
    else:
        auth = MongoAuthStore(mongomock.MongoClient())
        storage = MongoCredentials

    alice = auth.register(
        "alice", "StrongPassword123!"
    )["id"]

    bob = auth.register(
        "bob", "StrongPassword123!"
    )["id"]

    return auth, storage, alice, bob


def vault_for(backend, provider):
    auth, storage, _, _ = backend
    return CredentialVault(
        storage(auth, provider),
        MASTER,
        provider
    )


@pytest.mark.parametrize("provider", PROVIDERS)
def test_provider_roundtrip(backend, provider):
    _, _, alice, bob = backend
    vault = vault_for(backend, provider)

    token = provider + "-synthetic-test-key-1234"

    assert vault.save(alice, token)
    assert vault.reveal(alice) == token
    assert vault.reveal(bob) is None
    assert vault.status(alice)["masked"].endswith("1234")
    assert token not in str(vault.storage.get(alice))


def test_provider_isolation(backend):
    _, _, alice, _ = backend

    for provider in PROVIDERS:
        assert vault_for(backend, provider).save(
            alice, provider + "-synthetic-key"
        )

    for provider in PROVIDERS:
        assert vault_for(backend, provider).reveal(
            alice
        ) == provider + "-synthetic-key"


def test_delete_only_selected_provider(backend):
    _, _, alice, _ = backend

    groq = vault_for(backend, "groq")
    gemini = vault_for(backend, "gemini")

    groq.save(alice, "synthetic-groq-key")
    gemini.save(alice, "synthetic-gemini-key")

    groq.delete(alice)

    assert groq.reveal(alice) is None
    assert gemini.reveal(alice) == "synthetic-gemini-key"


def test_cross_provider_ciphertext_rejected(backend):
    _, _, alice, _ = backend

    groq = vault_for(backend, "groq")
    gemini = vault_for(backend, "gemini")

    groq.save(alice, "synthetic-groq-key")
    gemini.storage.save(alice, groq.storage.get(alice))

    with pytest.raises(CredentialError):
        gemini.reveal(alice)


def test_cross_owner_ciphertext_rejected(backend):
    _, _, alice, bob = backend

    vault = vault_for(backend, "gemini")
    vault.save(alice, "synthetic-gemini-key")
    vault.storage.save(bob, vault.storage.get(alice))

    with pytest.raises(CredentialError):
        vault.reveal(bob)


def test_openrouter_legacy_context(backend):
    _, _, alice, _ = backend
    vault = vault_for(backend, "openrouter")

    assert vault.context(alice) == (
        f"researchmind:openrouter:v1:{alice}".encode()
    )


def test_unknown_provider_rejected(backend):
    auth, storage, _, _ = backend

    with pytest.raises(CredentialError):
        storage(auth, "unknown")


def test_missing_account_cannot_save(backend):
    vault = vault_for(backend, "groq")
    assert not vault.save(
        "missing-owner", "synthetic-test-key"
    )


def test_account_deletion_removes_credentials(backend):
    auth, _, alice, _ = backend

    for provider in PROVIDERS:
        vault_for(backend, provider).save(
            alice, "synthetic-" + provider
        )

    if isinstance(auth, MongoAuthStore):
        auth.users.delete_one({"id": alice})
    else:
        with auth.connect() as connection:
            connection.execute(
                "DELETE FROM users WHERE id = ?",
                (alice,)
            )

    for provider in PROVIDERS:
        assert vault_for(
            backend, provider
        ).reveal(alice) is None


def test_feature_disabled(monkeypatch, backend):
    auth, _, _, _ = backend
    monkeypatch.setenv("RESEARCH_CHAT_ENABLED", "1")
    monkeypatch.setenv("RESEARCH_BYOK_ENABLED", "0")

    assert create_vault(
        auth, isinstance(auth, MongoAuthStore), "groq"
    ) is None
