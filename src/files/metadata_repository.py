
import os
import json
import sqlite3

from contextlib import contextmanager
from datetime import datetime

from src.config import data_path
from src.files.metadata import FileMetadata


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


class MetadataRepository:

    def __init__(self, database_path=data_path("metadata.db")):

        self.database_path = database_path

        os.makedirs(os.path.dirname(database_path), exist_ok=True)

        self.create_table()

    # Krijimi i tabeles per metadata
    def create_table(self):

        with database_connection(self.database_path) as connection:

            connection.execute("""
                CREATE TABLE IF NOT EXISTS files (
                    file_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    file_type TEXT,
                    owner TEXT NOT NULL,
                    upload_date TEXT NOT NULL,
                    is_deleted INTEGER DEFAULT 0,
                    deletion_date TEXT,
                    retention_until TEXT,
                    chunk_map TEXT,
                    folder_id TEXT
                )
            """)

            # Migrimi i databazave te krijuara para dosjeve. Fajllat
            # ekzistues mbeten pa dosje, pra privat te pronari.
            columns = [
                row[1]
                for row in connection.execute("PRAGMA table_info(files)")
            ]

            if "folder_id" not in columns:
                connection.execute(
                    "ALTER TABLE files ADD COLUMN folder_id TEXT"
                )

    # Ruajtja e metadata-ve ne databaze
    def save(self, metadata):

        with database_connection(self.database_path) as connection:

            connection.execute("""
                INSERT OR REPLACE INTO files (
                    file_id,
                    filename,
                    file_size,
                    file_type,
                    owner,
                    upload_date,
                    is_deleted,
                    deletion_date,
                    retention_until,
                    chunk_map,
                    folder_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                metadata.file_id,
                metadata.filename,
                metadata.file_size,
                metadata.file_type,
                metadata.owner,
                metadata.upload_date.isoformat(),
                int(metadata.is_deleted),
                metadata.deletion_date.isoformat()
                    if metadata.deletion_date else None,
                metadata.retention_until.isoformat()
                    if metadata.retention_until else None,
                json.dumps(metadata.chunk_map)
                    if metadata.chunk_map is not None else None,
                metadata.folder_id
            ))

    # Marrja e te gjitha metadata-ve
    def get_all(self):

        with database_connection(self.database_path) as connection:

            connection.row_factory = sqlite3.Row

            rows = connection.execute(
                "SELECT * FROM files"
            ).fetchall()

        return [self.row_to_metadata(row) for row in rows]

    # Kerkimi i metadata-s sipas ID-se
    def get_by_id(self, file_id):

        with database_connection(self.database_path) as connection:

            connection.row_factory = sqlite3.Row

            row = connection.execute(
                "SELECT * FROM files WHERE file_id = ?",
                (file_id,)
            ).fetchone()

        if row is None:
            return None

        return self.row_to_metadata(row)

    # Konvertimi i rreshtit ne objekt FileMetadata
    def row_to_metadata(self, row):

        return FileMetadata(
            file_id=row["file_id"],
            filename=row["filename"],
            file_size=row["file_size"],
            file_type=row["file_type"],
            owner=row["owner"],
            upload_date=datetime.fromisoformat(row["upload_date"]),
            is_deleted=bool(row["is_deleted"]),
            deletion_date=datetime.fromisoformat(row["deletion_date"])
                if row["deletion_date"] else None,
            retention_until=datetime.fromisoformat(row["retention_until"])
                if row["retention_until"] else None,
            chunk_map=json.loads(row["chunk_map"])
                if row["chunk_map"] else None,
            folder_id=row["folder_id"]
        )

    # Madhesia logjike e fajllave te pronarit, perfshire koshin
    def get_owner_bytes(self, owner):

        with database_connection(self.database_path) as connection:

            return connection.execute("""
                SELECT COALESCE(SUM(file_size), 0)
                FROM files
                WHERE owner = ? COLLATE NOCASE
            """, (owner,)).fetchone()[0]

    # Fshirja e metadata-s nga databaza
    def delete(self, file_id):

        with database_connection(self.database_path) as connection:

            connection.execute(
                "DELETE FROM files WHERE file_id = ?",
                (file_id,)
            )
