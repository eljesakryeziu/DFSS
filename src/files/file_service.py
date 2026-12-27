
import os
import shutil
import uuid

from datetime import datetime, timedelta

from src.config import data_path
from src.files.metadata import FileMetadata
from src.files.metadata_repository import MetadataRepository
from src.admin.audit_log import AuditLog


class FileService:

    def __init__(
        self,
        storage_path=data_path("uploads"),
        metadata_database_path=data_path("metadata.db"),
        audit_database_path=data_path("audit.db")
    ):

        self.storage_path = storage_path
        self.repository = MetadataRepository(metadata_database_path)
        self.audit_log = AuditLog(audit_database_path)
        self.files = {}

        # Vendoset nga file_routes; pa te kuota nuk kontrollohet
        self.quota_service = None

        os.makedirs(self.storage_path, exist_ok=True)

        # Ngarkimi i metadata-ve nga databaza
        self.load_files()

        # Kontrollimi i afatit te ruajtjes
        self.check_retention()

    # Ngarkimi i metadata-ve nga databaza
    def load_files(self):

        metadata_list = self.repository.get_all()

        for metadata in metadata_list:
            self.files[metadata.file_id] = metadata

    # Ngarkimi i fajllit
    def upload_file(self, uploaded_file, owner, folder_id=None):

        # Madhesia reale matet ne server, jo sipas klientit
        uploaded_file.seek(0, os.SEEK_END)
        file_size = uploaded_file.tell()
        uploaded_file.seek(0)

        if self.quota_service is None:
            return self.store_file(uploaded_file, owner, folder_id)

        reservation = self.quota_service.reserve(owner, file_size)

        try:
            return self.store_file(uploaded_file, owner, folder_id)

        finally:
            # Pas suksesit madhesia llogaritet nga metadata; pas deshtimit
            # hapesira lirohet
            self.quota_service.release(reservation)

    
    # Ruajtja e permbajtjes dhe metadata-s; deshtimi nuk le mbetje
    def store_file(self, uploaded_file, owner, folder_id):

        file_id = str(uuid.uuid4())

        filename = os.path.basename(uploaded_file.filename)
        file_path = os.path.join(self.storage_path, file_id)

        try:
            # Ruajtja e permbajtjes se fajllit
            with open(file_path, "wb") as file:
                shutil.copyfileobj(uploaded_file, file)

            metadata = FileMetadata(
                file_id=file_id,
                filename=filename,
                file_size=os.path.getsize(file_path),
                file_type=os.path.splitext(filename)[1].lower(),
                owner=owner,
                upload_date=datetime.now(),
                folder_id=folder_id
            )

            self.repository.save(metadata)

        except Exception as error:

            # Pastrimi i fajllit fizik
            if os.path.exists(file_path):
                os.remove(file_path)

            # Pastrimi i metadata-s
            self.repository.delete(file_id)

            # Regjistrimi i ngarkimit te deshtuar
            try:
                self.audit_log.record(
                    owner,
                    "UPLOAD_FAILED",
                    file_id,
                    "Ngarkimi deshtoi per fajllin: " + filename
                    + " (" + type(error).__name__ + ")"
                )
            except Exception:
                pass

            raise

        # Regjistrimi i ngarkimit te suksesshem
        self.audit_log.record(
            owner,
            "UPLOAD",
            file_id,
            "Fajlli u ngarkua: " + filename
        )

        self.files[file_id] = metadata

        return metadata
  

    # Pershkrimi permend pronarin kur veprimin e kryen dikush tjeter
    def describe(self, text, metadata, actor):

        description = text + metadata.filename

        if actor and actor.lower() != metadata.owner.lower():
            description += " (pronari: " + metadata.owner + ")"

        return description

    # Perfshin edhe koshin, qe dosja te mos fshihet para fajllave te saj
    def folder_has_files(self, folder_id):

        return any(
            metadata.folder_id == folder_id
            for metadata in list(self.files.values())
        )

    # Kerkimi i fajllave
    def search_files(self, filename=None, owner=None, file_type=None):

        results = []

        # Lejon kerkimin me ose pa pike (pdf ose .pdf)
        if file_type:
            file_type = "." + file_type.lower().lstrip(".")

        for metadata in list(self.files.values()):

            if metadata.is_deleted:
                continue

            if filename and filename.lower() not in metadata.filename.lower():
                continue

            if owner and owner.lower() != metadata.owner.lower():
                continue

            if file_type and file_type != metadata.file_type.lower():
                continue

            results.append(metadata)

        return results

    # Shfaqja e fajllave te fshire ne shporte
    def get_deleted_files(self):

        return [
            metadata
            for metadata in list(self.files.values())
            if metadata.is_deleted
        ]

    # Fshirja e fajllit ne shporte
    def delete_file(self, file_id, actor=None):

        metadata = self.files.get(file_id)

        if metadata is None or metadata.is_deleted:

            self.audit_log.record(
                actor or "unknown",
                "DELETE_FAILED",
                file_id,
                "Fshirja deshtoi: fajlli nuk u gjet ose ishte i fshire"
            )

            return False

        metadata.is_deleted = True
        metadata.deletion_date = datetime.now()

        # Afati per rikthimin e fajllit eshte 30 dite
        metadata.retention_until = (
            metadata.deletion_date + timedelta(days=30)
        )

        self.repository.save(metadata)

        # Regjistrimi i fshirjes ne audit log
        self.audit_log.record(
            actor or metadata.owner,
            "DELETE",
            file_id,
            self.describe("Fajlli u dergua ne shporte: ", metadata, actor)
        )

        return True

    
    # Rikthimi i fajllit brenda 30 diteve
    def restore_file(self, file_id, actor=None):

        metadata = self.files.get(file_id)

        if metadata is None:
            self.audit_log.record(
                actor or "unknown",
                "RESTORE_FAILED",
                file_id,
                "Rikthimi deshtoi: fajlli nuk u gjet"
            )
            return False

        if not metadata.is_deleted:
            self.audit_log.record(
                actor or metadata.owner,
                "RESTORE_FAILED",
                file_id,
                "Rikthimi deshtoi: fajlli nuk eshte i fshire"
            )
            return False

        if metadata.retention_until is None:
            self.audit_log.record(
                actor or metadata.owner,
                "RESTORE_FAILED",
                file_id,
                "Rikthimi deshtoi: afati i ruajtjes mungon"
            )
            return False

        if datetime.now() >= metadata.retention_until:
            self.audit_log.record(
                actor or metadata.owner,
                "RESTORE_FAILED",
                file_id,
                "Rikthimi deshtoi: afati prej 30 ditesh ka skaduar"
            )
            return False

        metadata.is_deleted = False
        metadata.deletion_date = None
        metadata.retention_until = None

        self.repository.save(metadata)

        # Regjistrimi i rikthimit ne audit log
        self.audit_log.record(
            actor or metadata.owner,
            "RESTORE",
            file_id,
            self.describe("Fajlli u rikthye: ", metadata, actor)
        )

        return True


    
    # Shkarkimi i fajllit
    def download_file(self, file_id, actor=None):

        metadata = self.files.get(file_id)

        if metadata is None or metadata.is_deleted:

            self.audit_log.record(
                actor or "unknown",
                "DOWNLOAD_FAILED",
                file_id,
                "Shkarkimi deshtoi: fajlli nuk u gjet ose eshte i fshire"
            )

            return None

        file_path = os.path.join(self.storage_path, file_id)

        if not os.path.exists(file_path):

            self.audit_log.record(
                actor or metadata.owner,
                "DOWNLOAD_FAILED",
                file_id,
                "Shkarkimi deshtoi: permbajtja e fajllit mungon ne server"
            )

            return None

        # Regjistrimi i shkarkimit ne audit log
        self.audit_log.record(
            actor or metadata.owner,
            "DOWNLOAD",
            file_id,
            self.describe("Fajlli u shkarkua: ", metadata, actor)
        )

        return file_path


    # Kontrollimi i afatit dhe fshirja permanente
    def check_retention(self):

        now = datetime.now()

        for file_id, metadata in list(self.files.items()):

            if not metadata.is_deleted:
                continue

            if metadata.retention_until is None:
                continue

            if now >= metadata.retention_until:

                file_path = os.path.join(self.storage_path, file_id)

                # Fshirja e permbajtjes se fajllit
                if os.path.exists(file_path):
                    os.remove(file_path)

                # Fshirja e metadata-s nga databaza
                self.repository.delete(file_id)

                # Regjistrimi i fshirjes permanente
                self.audit_log.record(
                    "system",
                    "PERMANENT_DELETE",
                    file_id,
                    self.describe(
                        "Fajlli u fshi pergjithmone: ", metadata, "system"
                    )
                )

                # Largimi i fajllit nga memoria
                del self.files[file_id]
