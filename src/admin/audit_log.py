
import os
import sqlite3

from contextlib import contextmanager
from datetime import datetime, timedelta

from src.config import data_path


@contextmanager
def database_connection(database_path):

    connection = sqlite3.connect(database_path)

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


class AuditLog:

    def __init__(self, database_path=data_path("audit.db")):

        self.database_path = database_path

        os.makedirs(os.path.dirname(database_path), exist_ok=True)

        self.create_table()

    def create_table(self):

        with database_connection(self.database_path) as connection:

            connection.execute("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    action TEXT NOT NULL,
                    file_id TEXT,
                    description TEXT,
                    timestamp TEXT NOT NULL
                )
            """)

    def record(self, username, action, file_id=None, description=None):

        with database_connection(self.database_path) as connection:

            connection.execute("""
                INSERT INTO audit_logs (
                    username,
                    action,
                    file_id,
                    description,
                    timestamp
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                username,
                action,
                file_id,
                description,
                datetime.now().isoformat()
            ))

    def get_all(self):

        with database_connection(self.database_path) as connection:

            connection.row_factory = sqlite3.Row

            rows = connection.execute("""
                SELECT *
                FROM audit_logs
                ORDER BY timestamp DESC
            """).fetchall()

        return [dict(row) for row in rows]

    def get_by_user(self, username):

        with database_connection(self.database_path) as connection:

            connection.row_factory = sqlite3.Row

            rows = connection.execute("""
                SELECT *
                FROM audit_logs
                WHERE username = ?
                ORDER BY timestamp DESC
            """, (username,)).fetchall()

        return [dict(row) for row in rows]

    def delete_expired_logs(self):

        expiration_date = datetime.now() - timedelta(days=365)

        with database_connection(self.database_path) as connection:

            connection.execute("""
                DELETE FROM audit_logs
                WHERE timestamp < ?
            """, (expiration_date.isoformat(),))
