"""Encrypted, owner-bound storage for explicitly selected personal OpenRouter keys."""

import base64
import json
import os
import secrets
from binascii import Error

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class CredentialError(ValueError):
    pass


PERSONAL_PROVIDERS = frozenset({"openrouter", "groq", "gemini"})


def check_provider(provider):
    if provider not in PERSONAL_PROVIDERS:
        raise CredentialError("Unsupported credential provider")
    return provider


class CredentialVault:
    def __init__(self, storage, encoded_key, provider="openrouter"):
        try:
            master = base64.b64decode(encoded_key, altchars=b"-_", validate=True)
        except (Error, ValueError) as exc:
            raise CredentialError("Invalid ResearchMind encryption key") from exc
        if len(master) != 32:
            raise CredentialError("ResearchMind encryption key must contain 32 bytes")
        self.aead = AESGCM(master)
        self.storage = storage
        self.provider = check_provider(provider)
        if getattr(storage, "provider", provider) != provider:
            raise CredentialError("Credential storage provider mismatch")

    def context(self, owner):
        return f"researchmind:{self.provider}:v1:{owner}".encode()

    def save(self, owner, token):
        nonce = secrets.token_bytes(12)
        encrypted = self.aead.encrypt(nonce, token.encode(), self.context(owner))
        return self.storage.save(owner, {
            "secret": base64.urlsafe_b64encode(nonce + encrypted).decode(),
            "last_four": token[-4:]
        })

    def has_key(self, owner):
        return self.storage.get(owner) is not None

    def status(self, owner):
        entry = self.storage.get(owner)
        return {"masked": f"••••{entry['last_four']}" if entry else None}

    def reveal(self, owner):
        entry = self.storage.get(owner)
        if entry is None:
            return None
        try:
            encrypted = base64.urlsafe_b64decode(entry["secret"])
            return self.aead.decrypt(encrypted[:12], encrypted[12:], self.context(owner)).decode()
        except (InvalidTag, ValueError) as exc:
            raise CredentialError("Reconnect your personal provider key") from exc

    def delete(self, owner):
        self.storage.delete(owner)


class MongoCredentials:
    def __init__(self, auth, provider="openrouter"):
        self.users = auth.users
        self.provider = check_provider(provider)
        self.field = f"workspace_{self.provider}_key"

    def get(self, owner):
        record = self.users.find_one({"id": owner}, {self.field: 1})
        return record.get(self.field) if record is not None else None

    def save(self, owner, entry):
        return self.users.update_one(
            {"id": owner}, {"$set": {self.field: entry}}
        ).matched_count == 1

    def delete(self, owner):
        self.users.update_one({"id": owner}, {"$unset": {self.field: ""}})


class SQLiteCredentials:
    def __init__(self, auth, provider="openrouter"):
        self.connect = auth.connect
        self.provider = check_provider(provider)
        self.table = (
            "workspace_credentials"
            if provider == "openrouter"
            else f"workspace_credentials_{provider}"
        )
        with self.connect() as connection:
            connection.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.table} (
                    owner TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    openrouter TEXT NOT NULL
                )
            """)

    def get(self, owner):
        with self.connect() as connection:
            record = connection.execute(
                f"SELECT openrouter FROM {self.table} WHERE owner = ?", (owner,)
            ).fetchone()
        return json.loads(record["openrouter"]) if record else None

    def save(self, owner, entry):
        with self.connect() as connection:
            result = connection.execute(f"""
                INSERT INTO {self.table} (owner, openrouter)
                SELECT id, ? FROM users WHERE id = ?
                ON CONFLICT(owner) DO UPDATE SET openrouter = excluded.openrouter
            """, (json.dumps(entry), owner))
        return result.rowcount == 1

    def delete(self, owner):
        with self.connect() as connection:
            connection.execute(f"DELETE FROM {self.table} WHERE owner = ?", (owner,))


def create_vault(auth, use_mongo, provider="openrouter"):
    if os.getenv("RESEARCH_CHAT_ENABLED") != "1" or os.getenv("RESEARCH_BYOK_ENABLED") != "1":
        return None
    key = os.getenv("RESEARCH_BYOK_ENCRYPTION_KEY", "")
    provider = check_provider(provider)
    storage = create_credential_storage(auth, use_mongo, provider)
    return CredentialVault(storage, key, provider)


def create_credential_storage(auth, use_mongo, provider):
    provider = check_provider(provider)
    return (
        MongoCredentials(auth, provider)
        if use_mongo
        else SQLiteCredentials(auth, provider)
    )
