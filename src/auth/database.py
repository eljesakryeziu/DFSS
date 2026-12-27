import sqlite3
from contextlib import contextmanager


class AuthDatabase:
    """Tabelat e grupeve, dosjeve dhe rezervimeve në databazën e llogarive.

    Tabela users krijohet nga UserRepository, i cili duhet krijuar më parë.
    """

    def __init__(self, database_path):
        self.database_path = database_path
        self.create_tables()

    @contextmanager
    def connection(self, immediate=False):
        """Me immediate=True merret kyçi i shkrimit para leximit të parë."""
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")

        try:
            if immediate:
                connection.execute("BEGIN IMMEDIATE")

            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create_tables(self):
        with self.connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS local_groups (
                    group_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    leader_id INTEGER NOT NULL REFERENCES users(user_id)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS group_members (
                    group_id INTEGER NOT NULL
                        REFERENCES local_groups(group_id) ON DELETE CASCADE,
                    user_id INTEGER NOT NULL REFERENCES users(user_id),
                    PRIMARY KEY (group_id, user_id)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS folders (
                    folder_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    owner_id INTEGER NOT NULL REFERENCES users(user_id),
                    parent_id TEXT REFERENCES folders(folder_id),
                    created_at TEXT NOT NULL
                )
            """)

            # Njësia së cilës i takon dosja (TOR 2.6). Shtohet veçmas, që të
            # vlejë edhe për databazat e krijuara para kësaj kolone.
            columns = [
                row["name"]
                for row in connection.execute("PRAGMA table_info(folders)")
            ]

            if "unit_group_id" not in columns:
                connection.execute("""
                    ALTER TABLE folders ADD COLUMN unit_group_id INTEGER
                    REFERENCES local_groups(group_id) ON DELETE SET NULL
                """)

            connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS unique_folder_name
                ON folders (
                    owner_id, COALESCE(parent_id, ''), name COLLATE NOCASE
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS folder_permissions (
                    folder_id TEXT NOT NULL
                        REFERENCES folders(folder_id) ON DELETE CASCADE,
                    subject_type TEXT NOT NULL
                        CHECK (subject_type IN ('user', 'group')),
                    subject_id INTEGER NOT NULL,
                    permission TEXT NOT NULL
                        CHECK (permission IN ('read', 'write')),
                    PRIMARY KEY (folder_id, subject_type, subject_id)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS quota_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(user_id),
                    reserved_bytes INTEGER NOT NULL
                        CHECK (reserved_bytes >= 0),
                    created_at REAL NOT NULL
                )
            """)
