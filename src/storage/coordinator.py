import json
import sqlite3
from threading import RLock

from contextlib import closing
from src.storage.chunk_manager import ChunkManager
from src.storage.integrity import Integrity
from src.storage.replication import Replication


class Coordinator:

    def __init__(self, nodes, database_path):
        self.nodes = {node.node_id: node for node in nodes}
        self.database_path = database_path
        self.lock = RLock()

        with closing(sqlite3.connect(self.database_path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS manifests (
                    file_id TEXT PRIMARY KEY,
                    metadata TEXT NOT NULL
                )
            """)

    def save_manifest(self, manifest):
        with closing(sqlite3.connect(self.database_path)) as db, db:
            db.execute("""
                INSERT OR REPLACE INTO manifests
                (file_id, metadata) VALUES (?, ?)
            """, (
                manifest["file_id"],
                json.dumps(manifest)
            ))

    def get_manifest(self, file_id):
        with closing(sqlite3.connect(self.database_path)) as db, db:
            result = db.execute(
                "SELECT metadata FROM manifests WHERE file_id = ?",
                (file_id,)
            ).fetchone()

        return json.loads(result[0]) if result else None

    def list_manifests(self):
        with closing(sqlite3.connect(self.database_path)) as db, db:
            rows = db.execute(
                "SELECT metadata FROM manifests"
            ).fetchall()

        return [json.loads(row[0]) for row in rows]

    def store_file(self, file_id, file, level="standard"):
        with self.lock:
            if self.get_manifest(file_id):
                raise ValueError("File already exists")

            Replication.replication_factor(level)

            manifest = {
                "file_id": file_id,
                "level": level,
                "size": 0,
                "chunks": []
            }

            try:
                for index, data in ChunkManager.split_file(file):
                    chunk_id = f"{file_id}_{index}"
                    checksum = Integrity.checksum(data)

                    replicas = Replication.store_replicas(
                        list(self.nodes.values()),
                        chunk_id,
                        data,
                        checksum,
                        level
                    )

                    manifest["chunks"].append({
                        "chunk_id": chunk_id,
                        "index": index,
                        "size": len(data),
                        "checksum": checksum,
                        "replicas": replicas
                    })

                    manifest["size"] += len(data)

                self.save_manifest(manifest)
                return manifest

            except Exception:
                for chunk in manifest["chunks"]:
                    for node_id in chunk["replicas"]:
                        self.nodes[node_id].delete_chunk(
                            chunk["chunk_id"]
                        )
                raise

    def read_file(self, file_id, output_file):
        with self.lock:
            manifest = self.get_manifest(file_id)

            if manifest is None:
                raise FileNotFoundError(file_id)

            chunks = sorted(
                manifest["chunks"],
                key=lambda chunk: chunk["index"]
            )

            for chunk in chunks:
                nodes = [
                    self.nodes[node_id]
                    for node_id in chunk["replicas"]
                ]

                data = Replication.read_replica(
                    nodes,
                    chunk["chunk_id"],
                    chunk["checksum"]
                )

                output_file.write(data)

    def delete_file(self, file_id):
        with self.lock:
            manifest = self.get_manifest(file_id)

            if manifest is None:
                return False

            manifest["deleting"] = True
            self.save_manifest(manifest)

            pending = False

            for chunk in manifest["chunks"]:
                replicas = set(
                    chunk["replicas"]
                    + chunk.get("retired_replicas", [])
                )

                for node_id in replicas:
                    try:
                        self.nodes[node_id].delete_chunk(
                            chunk["chunk_id"]
                        )

                    except OSError:
                        pending = True

            if pending:
                return False

            with closing(sqlite3.connect(self.database_path)) as db, db:
                db.execute(
                    "DELETE FROM manifests WHERE file_id = ?",
                    (file_id,)
                )

            return True