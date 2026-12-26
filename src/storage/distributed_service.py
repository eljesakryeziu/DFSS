import os
import uuid
import tempfile

from pathlib import Path
from datetime import datetime

from src.config import data_path
from src.files.file_service import FileService
from src.files.metadata import FileMetadata

from src.storage.storage_node import StorageNode
from src.storage.coordinator import Coordinator
from src.monitoring.heartbeat import HeartbeatMonitor
from src.monitoring.recovery import RecoveryManager


class DistributedFileService(FileService):

    def __init__(
        self,
        storage_path=data_path("uploads"),
        metadata_database_path=data_path("metadata.db"),
        audit_database_path=data_path("audit.db")
    ):
        root = Path(storage_path).parent / "distributed"
        root.mkdir(parents=True, exist_ok=True)

        self.nodes = [
            StorageNode(f"node{i}", root / f"node{i}")
            for i in range(1, 5)
        ]

        self.coordinator = Coordinator(
            self.nodes, root / "chunks.db"
        )

        self.monitor = HeartbeatMonitor(
            self.nodes, on_event=self.node_event
        )

        self.recovery = RecoveryManager(
            self.coordinator, self.monitor
        )

        super().__init__(
            storage_path,
            metadata_database_path,
            audit_database_path
        )

    def node_event(self, event, node_id):
        self.audit_log.record(
            "system", event, None, node_id
        )


    def upload_file(self, uploaded_file, owner,
                    folder_id=None, level="standard"):

        uploaded_file.seek(0, os.SEEK_END)
        file_size = uploaded_file.tell()
        uploaded_file.seek(0)

        if self.quota_service is None:
            return self.store_file(
                uploaded_file, owner, folder_id, level
            )

        reservation = self.quota_service.reserve(owner, file_size)

        try:
            return self.store_file(
                uploaded_file, owner, folder_id, level
            )

        finally:
            self.quota_service.release(reservation)



    def upload_file(self, uploaded_file, owner,
                    folder_id=None, level="standard"):

        uploaded_file.seek(0, os.SEEK_END)
        file_size = uploaded_file.tell()
        uploaded_file.seek(0)

        if self.quota_service is None:
            return self.store_file(
                uploaded_file, owner, folder_id, level
            )

        reservation = self.quota_service.reserve(owner, file_size)

        try:
            return self.store_file(
                uploaded_file, owner, folder_id, level
            )

        finally:
            self.quota_service.release(reservation)

    def store_file(self, uploaded_file, owner, folder_id,
                   level="standard"):

        file_id = str(uuid.uuid4())
        filename = os.path.basename(uploaded_file.filename)

        try:
            manifest = self.coordinator.store_file(
                file_id, uploaded_file, level
            )

            metadata = FileMetadata(
                file_id=file_id,
                filename=filename,
                file_size=manifest["size"],
                file_type=os.path.splitext(filename)[1].lower(),
                owner=owner,
                upload_date=datetime.now(),
                folder_id=folder_id,
                chunk_map=manifest
            )

            self.repository.save(metadata)

            self.audit_log.record(
                owner, "UPLOAD", file_id, filename
            )

        except Exception:
            self.coordinator.delete_file(file_id)
            self.repository.delete(file_id)
            raise

        self.files[file_id] = metadata

        return metadata

    def download_file(self, file_id, actor=None):
        metadata = self.files.get(file_id)

        if metadata is None or metadata.is_deleted:
            return super().download_file(file_id, actor)

        manifest = self.coordinator.get_manifest(file_id)

        # Mbështetje per skedaret e vjeter
        if manifest is None:
            return super().download_file(file_id, actor)

        output = tempfile.SpooledTemporaryFile(
            max_size=8_000_000, mode="w+b"
        )

        try:
            self.coordinator.read_file(file_id, output)
            output.seek(0)

            self.audit_log.record(
                actor or metadata.owner,
                "DOWNLOAD",
                file_id,
                metadata.filename
            )

            return output

        except Exception:
            output.close()
            raise

    def check_retention(self):
        now = datetime.now()

        for file_id, metadata in list(self.files.items()):

            if not metadata.is_deleted:
                continue

            if metadata.retention_until is None:
                continue

            if now < metadata.retention_until:
                continue

            manifest = self.coordinator.get_manifest(file_id)

            if manifest is not None:
                if not self.coordinator.delete_file(file_id):
                    continue

            file_path = os.path.join(self.storage_path, file_id)

            if os.path.exists(file_path):
                os.remove(file_path)

            self.repository.delete(file_id)

            self.audit_log.record(
                "system", "PERMANENT_DELETE",
                file_id, metadata.filename
            )

            del self.files[file_id]

    def run_storage_maintenance(self):
        events = self.recovery.recover()

        for event in events:
            self.audit_log.record(
                "system",
                event["event"],
                None,
                str(event)
            )

        for manifest in self.coordinator.list_manifests():
            metadata = self.files.get(manifest["file_id"])

            if metadata and metadata.chunk_map != manifest:
                metadata.chunk_map = manifest
                self.repository.save(metadata)

            elif not metadata and manifest.get("deleting"):
                self.coordinator.delete_file(manifest["file_id"])

        self.check_retention()

        return events