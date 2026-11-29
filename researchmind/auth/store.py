import hashlib
import hmac
import re
import secrets
import sqlite3
import time

from pathlib import Path
from contextlib import contextmanager
from uuid import uuid4

from researchmind.auth.passwords import (
    hash_password,
    verify_password
)


class AuthStore:

    SESSION_TTL = 7 * 24 * 60 * 60

    def __init__(self, path):

        self.path = Path(path)

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.dummy_password = hash_password(
            secrets.token_hex(24)
        )

        with self.connect() as connection:

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    csrf_hash TEXT NOT NULL,
                    expires_at INTEGER NOT NULL,
                    FOREIGN KEY(user_id)
                        REFERENCES users(id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_session_user
                ON sessions(user_id);

                CREATE INDEX IF NOT EXISTS idx_session_expiry
                ON sessions(expires_at);
            """)

    @contextmanager
    def connect(self):

        connection = sqlite3.connect(
            self.path,
            timeout=10
        )

        connection.row_factory = sqlite3.Row

        try:

            connection.execute("PRAGMA foreign_keys=ON")

            with connection:
                yield connection

        finally:

            connection.close()

    @staticmethod
    def digest(value):

        return hashlib.sha256(
            value.encode("utf-8")
        ).hexdigest()

    def register(self, username, password):

        username = username.strip().lower()

        if not re.fullmatch(
            r"[a-z0-9_.-]{3,32}",
            username
        ):
            raise ValueError("Invalid username")

        encoded = hash_password(password)
        user_id = str(uuid4())

        try:

            with self.connect() as connection:

                connection.execute("""
                    INSERT INTO users
                    VALUES (?, ?, ?, ?)
                """, (
                    user_id,
                    username,
                    encoded,
                    int(time.time())
                ))

        except sqlite3.IntegrityError:

            raise ValueError(
                "Username unavailable"
            ) from None

        return {
            "id": user_id,
            "username": username
        }

    def authenticate(self, username, password):

        username = username.strip().lower()

        with self.connect() as connection:

            row = connection.execute("""
                SELECT * FROM users
                WHERE username=?
            """, (username,)).fetchone()

        encoded = (
            row["password_hash"]
            if row else self.dummy_password
        )

        valid = verify_password(password, encoded)

        if not row or not valid:
            return None

        return {
            "id": row["id"],
            "username": row["username"]
        }

    def create_session(self, user_id):

        token = secrets.token_urlsafe(48)
        csrf = secrets.token_urlsafe(32)

        expires = int(time.time()) + self.SESSION_TTL

        with self.connect() as connection:

            connection.execute("""
                DELETE FROM sessions
                WHERE expires_at <= ?
            """, (int(time.time()),))

            connection.execute("""
                INSERT INTO sessions
                VALUES (?, ?, ?, ?)
            """, (
                self.digest(token),
                user_id,
                self.digest(csrf),
                expires
            ))

        return {
            "token": token,
            "csrf": csrf,
            "expires_at": expires
        }

    def resolve_session(self, token):

        if not token or len(token) > 256:
            return None

        with self.connect() as connection:

            row = connection.execute("""
                SELECT users.id, users.username
                FROM sessions
                JOIN users ON users.id = sessions.user_id
                WHERE token_hash=?
                AND expires_at > ?
            """, (
                self.digest(token),
                int(time.time())
            )).fetchone()

        return dict(row) if row else None

    def verify_csrf(self, token, csrf):

        if not token or not csrf:
            return False

        if len(token) > 256 or len(csrf) > 256:
            return False

        with self.connect() as connection:

            row = connection.execute("""
                SELECT csrf_hash FROM sessions
                WHERE token_hash=?
                AND expires_at > ?
            """, (
                self.digest(token),
                int(time.time())
            )).fetchone()

        return bool(
            row and hmac.compare_digest(
                row["csrf_hash"],
                self.digest(csrf)
            )
        )

    def revoke_session(self, token):

        if not token or len(token) > 256:
            return

        with self.connect() as connection:

            connection.execute("""
                DELETE FROM sessions
                WHERE token_hash=?
            """, (self.digest(token),))
