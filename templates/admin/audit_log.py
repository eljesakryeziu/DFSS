
import os
import sqlite3

from datetime import datetime, timedelta


class AuditLog:

    def __init__(self, database_path="storage/audit.db"):

        self.database_path = database_path

        os.makedirs(
            os.path.dirname(database_path),
            exist_ok=True
        )

        self.create_table()

    # Krijimi i tabeles per audit log
    def create_table(self):

        with sqlite3.connect(self.database_path) as connection:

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

    # Regjistrimi i nje veprimi
    def record(self, username, action, file_id=None, description=None):

        with sqlite3.connect(self.database_path) as connection:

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

    # Marrja e te gjitha regjistrimeve
    def get_all(self):

        with sqlite3.connect(self.database_path) as connection:

            connection.row_factory = sqlite3.Row

            rows = connection.execute("""
                SELECT *
                FROM audit_logs
                ORDER BY timestamp DESC
            """).fetchall()

        return [dict(row) for row in rows]

    # Kerkimi i regjistrimeve sipas perdoruesit
    def get_by_user(self, username):

        with sqlite3.connect(self.database_path) as connection:

            connection.row_factory = sqlite3.Row

            rows = connection.execute("""
                SELECT *
                FROM audit_logs
                WHERE username = ?
                ORDER BY timestamp DESC
            """, (username,)).fetchall()

        return [dict(row) for row in rows]

    # Fshirja e regjistrimeve me te vjetra se 12 muaj
    def delete_expired_logs(self):

        expiration_date = datetime.now() - timedelta(days=365)

        with sqlite3.connect(self.database_path) as connection:

            connection.execute("""
                DELETE FROM audit_logs
                WHERE timestamp < ?
            """, (expiration_date.isoformat(),))
