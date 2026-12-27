import sqlite3
from contextlib import contextmanager
from pathlib import Path

from werkzeug.security import generate_password_hash

from src.config import data_path


class UserRepository:

    ALLOWED_ROLES = {"user", "leader", "data_officer", "admin"}
    MAX_QUOTA_BYTES = 10**15

    def __init__(self, database_path=data_path("auth.db")):
        self.database_path = database_path

        Path(database_path).parent.mkdir(parents=True, exist_ok=True)

        self.create_table()

    @contextmanager
    def connection(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row

        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create_table(self):
        with self.connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user'
                        CHECK (
                            role IN (
                                'user',
                                'leader',
                                'data_officer',
                                'admin'
                            )
                        ),
                    is_active INTEGER NOT NULL DEFAULT 1
                        CHECK (is_active IN (0, 1)),
                    quota_bytes INTEGER NOT NULL DEFAULT 10000000000
                        CHECK (quota_bytes >= 0)
                )
            """)

    def create_user(self, username, password, role="user", is_active=True):
        username = username.strip().lower()

        if not 3 <= len(username) <= 64:
            raise ValueError("Emri i përdoruesit duhet të ketë 3–64 karaktere.")

        if len(password) < 12:
            raise ValueError("Fjalëkalimi duhet të ketë së paku 12 karaktere.")

        if role not in self.ALLOWED_ROLES:
            raise ValueError("Roli nuk është i vlefshëm.")

        password_hash = generate_password_hash(password)

        with self.connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO users (
                    username,
                    password_hash,
                    role,
                    is_active
                )
                VALUES (?, ?, ?, ?)
            """,
                (username, password_hash, role, int(is_active)),
            )

            return cursor.lastrowid

    def get_by_username(self, username):
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE username = ?", (username.strip().lower(),)
            ).fetchone()

        return dict(row) if row else None

    def get_by_id(self, user_id):
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()

        return dict(row) if row else None

    def list_users(self):
        with self.connection() as connection:
            rows = connection.execute("""
                SELECT user_id, username, role, is_active, quota_bytes
                FROM users ORDER BY username
            """).fetchall()

        return [dict(row) for row in rows]

    def _update_keeping_admin(self, assignment, value, keeps_admin, user_id):
        # Kontrolli dhe ndryshimi janë një komandë e vetme, prandaj dy
        # kërkesa të njëkohshme nuk mund ta heqin adminin e fundit.
        with self.connection() as connection:
            updated = connection.execute(
                f"""
                UPDATE users SET {assignment}
                WHERE user_id = ? AND (
                    ? OR role != 'admin' OR is_active = 0
                    OR (SELECT COUNT(*) FROM users
                        WHERE role = 'admin' AND is_active = 1) > 1
                )
                """,
                (value, user_id, keeps_admin),
            ).rowcount

        if not updated:
            raise ValueError("Duhet të mbetet së paku një administrator aktiv.")

    def set_role(self, user_id, role):
        if role not in self.ALLOWED_ROLES:
            raise ValueError("Roli nuk është i vlefshëm.")

        self._update_keeping_admin("role = ?", role, role == "admin", user_id)

    def set_active(self, user_id, is_active):
        self._update_keeping_admin(
            "is_active = ?", int(is_active), bool(is_active), user_id
        )

    def set_quota(self, user_id, quota_bytes):
        if not 0 <= quota_bytes <= self.MAX_QUOTA_BYTES:
            raise ValueError("Kuota nuk është e vlefshme.")

        with self.connection() as connection:
            connection.execute(
                "UPDATE users SET quota_bytes = ? WHERE user_id = ?",
                (quota_bytes, user_id),
            )
