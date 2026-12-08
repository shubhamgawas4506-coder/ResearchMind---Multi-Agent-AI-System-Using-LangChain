"""Explicit memory preferences. ResearchMind never creates these notes automatically."""

import json
import re

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS


def empty_memory():
    return {"enabled": False, "revision": 0, "notes": []}


def select_notes(preferences, message):
    if not preferences["enabled"]:
        return []
    query = {word for word in re.findall(r"\w{2,}", message.casefold())
             if word not in ENGLISH_STOP_WORDS}
    if not query:
        return []

    def score(note):
        words = set(re.findall(r"\w{2,}", note.casefold()))
        return len(query & words)

    ranked = sorted(preferences["notes"], key=score, reverse=True)
    return [note for note in ranked[:3] if score(note)]


class MongoPersonalMemory:
    def __init__(self, auth):
        self.users = auth.users

    def get(self, owner):
        account = self.users.find_one({"id": owner}, {"workspace_memory": 1})
        return account.get("workspace_memory", empty_memory()) if account is not None else None

    def replace(self, owner, revision, memory):
        where = {"id": owner, "workspace_memory.revision": revision}
        if revision == 0:
            del where["workspace_memory.revision"]
            where["$or"] = [
                {"workspace_memory.revision": 0},
                {"workspace_memory": {"$exists": False}}
            ]
        return self.users.update_one(where, {"$set": {"workspace_memory": memory}}).matched_count == 1


class SQLitePersonalMemory:
    def __init__(self, auth):
        self.connect = auth.connect
        with self.connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS workspace_memory (
                    owner TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    revision INTEGER NOT NULL,
                    content TEXT NOT NULL
                )
            """)

    def get(self, owner):
        with self.connect() as connection:
            row = connection.execute("""
                SELECT workspace_memory.content
                FROM users LEFT JOIN workspace_memory ON workspace_memory.owner = users.id
                WHERE users.id = ?
            """, (owner,)).fetchone()
        if row is None:
            return None
        return json.loads(row["content"]) if row["content"] else empty_memory()

    def replace(self, owner, revision, memory):
        content = json.dumps(memory, ensure_ascii=False)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not connection.execute("SELECT 1 FROM users WHERE id = ?", (owner,)).fetchone():
                return False
            if revision == 0:
                result = connection.execute("""
                    INSERT INTO workspace_memory (owner, revision, content)
                    VALUES (?, ?, ?) ON CONFLICT(owner) DO NOTHING
                """, (owner, memory["revision"], content))
            else:
                result = connection.execute("""
                    UPDATE workspace_memory SET revision = ?, content = ?
                    WHERE owner = ? AND revision = ?
                """, (memory["revision"], content, owner, revision))
            return result.rowcount == 1
