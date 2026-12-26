import time


class HeartbeatMonitor:

    HEARTBEAT_INTERVAL = 10
    TIMEOUT = 30
    RECOVERY_DELAY = 600

    def __init__(self, nodes, on_event=None, clock=time.monotonic):
        self.nodes = {node.node_id: node for node in nodes}
        self.on_event = on_event
        self.clock = clock

        now = self.clock()

        self.last_heartbeat = {
            node_id: now for node_id in self.nodes
        }

        self.unreachable_since = {}

    def emit_event(self, event, node_id):
        if self.on_event:
            self.on_event(event, node_id)

    def receive_heartbeat(self, node_id):
        self.last_heartbeat[node_id] = self.clock()

        if node_id in self.unreachable_since:
            del self.unreachable_since[node_id]
            self.emit_event("NODE_RECOVERED", node_id)

    def check_nodes(self):
        now = self.clock()

        for node_id, node in self.nodes.items():
            elapsed = now - self.last_heartbeat[node_id]

            if node.online and elapsed >= self.HEARTBEAT_INTERVAL:
                self.receive_heartbeat(node_id)

            elif not node.online and elapsed >= self.TIMEOUT:
                if node_id not in self.unreachable_since:
                    self.unreachable_since[node_id] = (
                        self.last_heartbeat[node_id] + self.TIMEOUT
                    )
                    self.emit_event("NODE_UNREACHABLE", node_id)

    def get_status(self, node_id):
        if node_id in self.unreachable_since:
            return "unreachable"

        return "active"

    def get_failed_nodes(self):
        now = self.clock()

        return [
            node_id
            for node_id, since in self.unreachable_since.items()
            if now - since > self.RECOVERY_DELAY
        ]