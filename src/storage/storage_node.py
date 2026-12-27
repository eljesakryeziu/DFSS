from pathlib import Path
import re

from src.storage.integrity import Integrity


class StorageNode:

    def __init__(self, node_id, directory, capacity=10_000_000_000):
        self.node_id = node_id
        self.directory = Path(directory)
        self.capacity = capacity
        self.online = True

        self.directory.mkdir(parents=True, exist_ok=True)

    def chunk_path(self, chunk_id):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", chunk_id):
            raise ValueError("Invalid chunk ID")

        return self.directory / f"{chunk_id}.chunk"

    def used_space(self):
        return sum(
            file.stat().st_size
            for file in self.directory.glob("*.chunk")
        )

    def free_space(self):
        return self.capacity - self.used_space()

    def store_chunk(self, chunk_id, data, checksum):
        if not self.online:
            raise ConnectionError("Node is offline")

        if not Integrity.verify(data, checksum):
            raise ValueError("Invalid checksum")

        path = self.chunk_path(chunk_id)
        existing_size = path.stat().st_size if path.exists() else 0

        if len(data) - existing_size > self.free_space():
            raise OSError("Not enough storage space")

        path.write_bytes(data)

    def read_chunk(self, chunk_id):
        if not self.online:
            raise ConnectionError("Node is offline")

        return self.chunk_path(chunk_id).read_bytes()

    def delete_chunk(self, chunk_id):
        if not self.online:
            raise ConnectionError("Node is offline")

        self.chunk_path(chunk_id).unlink(missing_ok=True)

    def set_online(self, status):
        self.online = status