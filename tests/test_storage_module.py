import io
import unittest
import tempfile
from pathlib import Path

from src.storage.storage_node import StorageNode
from src.storage.coordinator import Coordinator
from src.monitoring.heartbeat import HeartbeatMonitor
from src.monitoring.recovery import RecoveryManager


class TestStorageModule(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)

        self.nodes = [
            StorageNode(f"node{i}", root / f"node{i}")
            for i in range(1, 5)
        ]

        self.coordinator = Coordinator(
            self.nodes, root / "storage.db"
        )

        self.now = 0

        self.monitor = HeartbeatMonitor(
            self.nodes, clock=lambda: self.now
        )

        self.recovery = RecoveryManager(
            self.coordinator, self.monitor
        )

    def tearDown(self):
        self.temp.cleanup()

    def upload(self, data, level="standard"):
        return self.coordinator.store_file(
            "test_file", io.BytesIO(data), level
        )

    def download(self):
        output = io.BytesIO()
        self.coordinator.read_file("test_file", output)
        return output.getvalue()

    def test_chunking(self):
        data = b"a" * 20_000_000
        manifest = self.upload(data)

        sizes = [c["size"] for c in manifest["chunks"]]

        self.assertEqual(
            sizes, [8_000_000, 8_000_000, 4_000_000]
        )
        self.assertEqual(self.download(), data)

    def test_standard_replication(self):
        manifest = self.upload(b"Test Standard")

        replicas = manifest["chunks"][0]["replicas"]
        self.assertEqual(len(set(replicas)), 2)

    def test_critical_replication(self):
        manifest = self.upload(b"Test Kritik", "kritik")

        replicas = manifest["chunks"][0]["replicas"]
        self.assertEqual(len(set(replicas)), 3)

    def test_download_with_failed_node(self):
        data = b"Distributed storage"
        manifest = self.upload(data)

        node_id = manifest["chunks"][0]["replicas"][0]
        self.coordinator.nodes[node_id].set_online(False)

        self.assertEqual(self.download(), data)

    def test_integrity_recovery(self):
        data = b"Original data"
        manifest = self.upload(data)

        chunk = manifest["chunks"][0]
        node_id = chunk["replicas"][0]
        node = self.coordinator.nodes[node_id]

        node.chunk_path(chunk["chunk_id"]).write_bytes(
            b"Corrupted data"
        )

        self.assertEqual(self.download(), data)

        self.recovery.recover()

        updated = self.coordinator.get_manifest("test_file")
        replicas = updated["chunks"][0]["replicas"]

        self.assertNotIn(node_id, replicas)
        self.assertEqual(len(replicas), 2)
        self.assertEqual(self.download(), data)

    def test_heartbeat(self):
        self.nodes[0].set_online(False)
        self.now = 30

        self.monitor.check_nodes()

        self.assertEqual(
            self.monitor.get_status("node1"),
            "unreachable"
        )

    def test_automatic_recovery(self):
        manifest = self.upload(b"Critical data", "kritik")

        node_id = manifest["chunks"][0]["replicas"][0]
        self.coordinator.nodes[node_id].set_online(False)

        self.now = 30
        self.monitor.check_nodes()

        self.now = 631
        self.recovery.recover()

        updated = self.coordinator.get_manifest("test_file")
        replicas = updated["chunks"][0]["replicas"]

        self.assertNotIn(node_id, replicas)
        self.assertEqual(len(set(replicas)), 3)
        self.assertEqual(self.download(), b"Critical data")

    def test_delete_file(self):
        self.upload(b"Delete test")

        self.coordinator.delete_file("test_file")

        self.assertIsNone(
            self.coordinator.get_manifest("test_file")
        )

        for node in self.nodes:
            self.assertEqual(node.used_space(), 0)


if __name__ == "__main__":
    unittest.main()