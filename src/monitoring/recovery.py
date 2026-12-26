from src.storage.integrity import Integrity
from src.storage.replication import Replication


class RecoveryManager:

    def __init__(self, coordinator, monitor):
        self.coordinator = coordinator
        self.monitor = monitor

    def is_valid(self, node, chunk):
        try:
            data = node.read_chunk(chunk["chunk_id"])

            return Integrity.verify(
                data, chunk["checksum"]
            )

        except OSError:
            return False

    def cleanup_retired(self, manifest, chunk):
        retired = chunk.setdefault("retired_replicas", [])

        for node_id in retired.copy():
            node = self.coordinator.nodes[node_id]

            if node.online:
                try:
                    node.delete_chunk(chunk["chunk_id"])
                    retired.remove(node_id)
                    self.coordinator.save_manifest(manifest)

                except OSError:
                    continue

    def recover(self):
        events = []

        with self.coordinator.lock:
            self.monitor.check_nodes()
            failed_nodes = self.monitor.get_failed_nodes()

            manifests = self.coordinator.list_manifests()

            # Te dhenat kritike kane prioritet
            manifests.sort(
                key=lambda item: item["level"].lower() != "kritik"
            )

            for manifest in manifests:
                if manifest.get("deleting"):
                    continue

                for chunk in manifest["chunks"]:

                    self.cleanup_retired(manifest, chunk)

                    for node_id in chunk["replicas"].copy():
                        node = self.coordinator.nodes[node_id]

                        if not node.online:
                            if node_id not in failed_nodes:
                                continue

                        elif self.is_valid(node, chunk):
                            continue

                        try:
                            replica_nodes = [
                                self.coordinator.nodes[r]
                                for r in chunk["replicas"]
                            ]

                            data = Replication.read_replica(
                                replica_nodes,
                                chunk["chunk_id"],
                                chunk["checksum"]
                            )

                            excluded = (
                                chunk["replicas"]
                                + chunk["retired_replicas"]
                            )

                            new_node = Replication.select_nodes(
                                list(self.coordinator.nodes.values()),
                                1,
                                len(data),
                                excluded
                            )[0]

                            new_node.store_chunk(
                                chunk["chunk_id"],
                                data,
                                chunk["checksum"]
                            )

                            chunk["replicas"].remove(node_id)
                            chunk["replicas"].append(new_node.node_id)

                            chunk["retired_replicas"].append(node_id)

                            self.coordinator.save_manifest(manifest)

                            self.cleanup_retired(manifest, chunk)

                            events.append({
                                "event": "REPLICA_REPAIRED",
                                "chunk_id": chunk["chunk_id"],
                                "old_node": node_id,
                                "new_node": new_node.node_id
                            })

                        except OSError as error:
                            events.append({
                                "event": "RECOVERY_FAILED",
                                "chunk_id": chunk["chunk_id"],
                                "reason": str(error)
                            })

        return events