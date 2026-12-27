from src.storage.integrity import Integrity


class Replication:

    @staticmethod
    def replication_factor(level):
        levels = {"standard": 2, "kritik": 3}

        if level.lower() not in levels:
            raise ValueError("Invalid protection level")

        return levels[level.lower()]

    @staticmethod
    def select_nodes(nodes, count, size, excluded=()):
        available = [
            node for node in nodes
            if node.online
            and node.free_space() >= size
            and node.node_id not in excluded
        ]

        available.sort(
            key=lambda node: node.free_space(),
            reverse=True
        )

        if len(available) < count:
            raise OSError("Not enough available nodes")

        return available[:count]

    @staticmethod
    def store_replicas(nodes, chunk_id, data, checksum, level):
        count = Replication.replication_factor(level)

        selected = Replication.select_nodes(
            nodes, count, len(data)
        )

        stored = []

        try:
            for node in selected:
                node.store_chunk(chunk_id, data, checksum)
                stored.append(node)

        except Exception:
            for node in stored:
                node.delete_chunk(chunk_id)
            raise

        return [node.node_id for node in stored]

    @staticmethod
    def read_replica(nodes, chunk_id, checksum):
        for node in nodes:
            try:
                data = node.read_chunk(chunk_id)

                if Integrity.verify(data, checksum):
                    return data

            except OSError:
                continue

        raise OSError("No valid replica available")