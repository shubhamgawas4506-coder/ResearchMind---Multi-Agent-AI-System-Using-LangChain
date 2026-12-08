import json
import re
from datetime import datetime, timezone
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING, ReturnDocument


MAX_CONVERSATIONS = 16
MAX_TRANSCRIPT_BYTES = 49_152


class CapacityReached(ValueError):
    pass


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def new_conversation(owner, title, messages=None):
    return {
        "id": str(uuid4()),
        "owner": owner,
        "title": title,
        "messages": messages or [],
        "updated_at": timestamp(),
        "archived": False,
        "revision": 0
    }


class MongoConversations:
    def __init__(self, auth):
        self.auth = auth
        self.collection = auth.users.database["conversations"]
        self.collection.create_index([("owner", ASCENDING), ("updated_at", DESCENDING)])
        self.collection.create_index("id", unique=True)

    def create(self, conversation):
        owner = conversation["owner"]

        def transaction(session):
            # Serialize concurrent creations and account deletion on the owner row.
            account = self.auth.users.update_one(
                {"id": owner}, {"$inc": {"chat_write_version": 1}}, session=session
            )
            if not account.matched_count:
                return False
            if self.collection.count_documents(
                {"owner": owner}, limit=MAX_CONVERSATIONS, session=session
            ) >= MAX_CONVERSATIONS:
                raise CapacityReached("Conversation limit reached. Delete an old conversation.")
            self.collection.insert_one(dict(conversation), session=session)
            return True

        with self.collection.database.client.start_session() as session:
            return session.with_transaction(transaction)

    def list(self, owner, query, archived):
        where = {"owner": owner, "archived": archived}
        if query:
            match = {"$regex": re.escape(query), "$options": "i"}
            where["$or"] = [{"title": match}, {"messages.content": match}]
        return list(self.collection.find(
            where, {"_id": 0, "owner": 0, "messages": 0}
        ).sort("updated_at", DESCENDING).limit(MAX_CONVERSATIONS))

    def get(self, owner, conversation):
        return self.collection.find_one(
            {"owner": owner, "id": conversation}, {"_id": 0, "owner": 0}
        )

    def update(self, owner, conversation, revision, fields):
        return self.collection.find_one_and_update(
            {"owner": owner, "id": conversation, "revision": revision},
            {"$set": {**fields, "updated_at": timestamp()}, "$inc": {"revision": 1}},
            projection={"_id": 0, "owner": 0},
            return_document=ReturnDocument.AFTER
        )

    def delete(self, owner, conversation):
        return bool(self.collection.delete_one({"owner": owner, "id": conversation}).deleted_count)


class SQLiteConversations:
    def __init__(self, auth):
        self.connect = auth.connect
        with self.connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    archived INTEGER NOT NULL,
                    revision INTEGER NOT NULL,
                    messages TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_conversations_owner
                    ON conversations(owner, updated_at DESC);
            """)

    @staticmethod
    def decode(row):
        if row is None:
            return None
        data = dict(row)
        data["archived"] = bool(data["archived"])
        if "messages" in data:
            data["messages"] = json.loads(data["messages"])
        return data

    def create(self, conversation):
        values = {**conversation, "messages": json.dumps(conversation["messages"], ensure_ascii=False)}
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not connection.execute(
                "SELECT 1 FROM users WHERE id = :owner", values
            ).fetchone():
                return False
            if connection.execute(
                "SELECT COUNT(*) FROM conversations WHERE owner = :owner", values
            ).fetchone()[0] >= MAX_CONVERSATIONS:
                raise CapacityReached("Conversation limit reached. Delete an old conversation.")
            connection.execute("""
                INSERT INTO conversations
                    (id, owner, title, updated_at, archived, revision, messages)
                VALUES
                    (:id, :owner, :title, :updated_at, :archived, :revision, :messages)
            """, values)
        return True

    def list(self, owner, query, archived):
        with self.connect() as connection:
            rows = connection.execute("""
                SELECT id, title, updated_at, archived, revision
                FROM conversations
                WHERE owner = ? AND archived = ? AND (
                    ? = '' OR instr(lower(title), lower(?)) > 0 OR EXISTS (
                        SELECT 1 FROM json_each(messages)
                        WHERE instr(lower(json_extract(value, '$.content')), lower(?)) > 0
                    )
                )
                ORDER BY updated_at DESC LIMIT ?
            """, (owner, archived, query, query, query, MAX_CONVERSATIONS))
            return [self.decode(row) for row in rows]

    def get(self, owner, conversation):
        with self.connect() as connection:
            row = connection.execute("""
                SELECT id, title, updated_at, archived, revision, messages
                FROM conversations WHERE id = ? AND owner = ?
            """, (conversation, owner)).fetchone()
        return self.decode(row)

    def update(self, owner, conversation, revision, fields):
        messages = fields.get("messages")
        with self.connect() as connection:
            row = connection.execute("""
                UPDATE conversations SET
                    title = coalesce(?, title),
                    archived = coalesce(?, archived),
                    messages = coalesce(?, messages),
                    updated_at = ?,
                    revision = revision + 1
                WHERE id = ? AND owner = ? AND revision = ?
                RETURNING id, title, updated_at, archived, revision, messages
            """, (
                fields.get("title"), fields.get("archived"),
                json.dumps(messages, ensure_ascii=False) if messages is not None else None,
                timestamp(), conversation, owner, revision
            )).fetchone()
        return self.decode(row)

    def delete(self, owner, conversation):
        with self.connect() as connection:
            result = connection.execute(
                "DELETE FROM conversations WHERE id = ? AND owner = ?", (conversation, owner)
            )
        return bool(result.rowcount)
