
import io
import os
import tempfile
import unittest

from datetime import datetime, timedelta

from src.files.file_service import FileService


class TestFileService(unittest.TestCase):

    def setUp(self):

        # Krijimi i folderit unik per secilin test
        self.temp_dir = tempfile.TemporaryDirectory(
            prefix="dfss_test_"
        )

        self.test_folder = self.temp_dir.name

        self.upload_folder = os.path.join(
            self.test_folder,
            "uploads"
        )

        os.makedirs(self.upload_folder, exist_ok=True)

        self.service = FileService(
            storage_path=self.upload_folder,
            metadata_database_path=os.path.join(
                self.test_folder,
                "metadata.db"
            ),
            audit_database_path=os.path.join(
                self.test_folder,
                "audit.db"
            )
        )

    def tearDown(self):

        # Fshirja e te dhenave testuese
        self.temp_dir.cleanup()

    # Testimi i ngarkimit te fajllit
    def test_upload_file(self):

        file = io.BytesIO(b"Test content")
        file.filename = "test.pdf"

        metadata = self.service.upload_file(file, "user1")

        self.assertEqual(metadata.filename, "test.pdf")
        self.assertEqual(metadata.owner, "user1")
        self.assertEqual(metadata.file_size, 12)

    # Testimi i kerkimit te fajllave
    def test_search_files(self):

        file = io.BytesIO(b"Test content")
        file.filename = "raporti.pdf"

        self.service.upload_file(file, "user1")

        results = self.service.search_files(
            filename="raporti",
            file_type=".pdf",
            owner="user1"
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].filename, "raporti.pdf")

    # Testimi i fshirjes dhe rikthimit
    def test_delete_and_restore(self):

        file = io.BytesIO(b"Test content")
        file.filename = "raporti.pdf"

        metadata = self.service.upload_file(file, "user1")

        self.assertTrue(
            self.service.delete_file(metadata.file_id)
        )

        self.assertTrue(metadata.is_deleted)

        self.assertTrue(
            self.service.restore_file(metadata.file_id)
        )

        self.assertFalse(metadata.is_deleted)

    # Testimi i fshirjes permanente pas 30 diteve
    def test_permanent_deletion_after_retention(self):

        file = io.BytesIO(b"Test content")
        file.filename = "test.pdf"

        metadata = self.service.upload_file(file, "user1")

        self.service.delete_file(metadata.file_id)

        # Simulimi i kalimit te 31 diteve
        metadata.deletion_date = (
            datetime.now() - timedelta(days=31)
        )

        metadata.retention_until = (
            datetime.now() - timedelta(days=1)
        )

        self.service.repository.save(metadata)

        file_path = os.path.join(
            self.service.storage_path,
            metadata.file_id
        )

        self.assertTrue(os.path.exists(file_path))

        # Kontrollimi i afatit
        self.service.check_retention()

        # Kontrollimi i fshirjes nga memoria
        self.assertNotIn(
            metadata.file_id,
            self.service.files
        )

        # Kontrollimi i fshirjes nga databaza
        self.assertIsNone(
            self.service.repository.get_by_id(
                metadata.file_id
            )
        )

        # Kontrollimi i fshirjes nga storage
        self.assertFalse(os.path.exists(file_path))

        # Kontrollimi i regjistrimit ne Audit Log
        logs = self.service.audit_log.get_all()

        permanent_deletions = [
            log for log in logs
            if log["action"] == "PERMANENT_DELETE"
        ]

        self.assertEqual(len(permanent_deletions), 1)

        self.assertEqual(
            permanent_deletions[0]["file_id"],
            metadata.file_id
        )

    # Testimi i refuzimit te rikthimit pas 30 diteve
    def test_restore_after_retention_expired(self):

        file = io.BytesIO(b"Test content")
        file.filename = "expired.pdf"

        metadata = self.service.upload_file(file, "user1")

        self.service.delete_file(metadata.file_id)

        # Simulimi i kalimit te 31 diteve
        metadata.retention_until = (
            datetime.now() - timedelta(days=1)
        )

        result = self.service.restore_file(metadata.file_id)

        self.assertFalse(result)
        self.assertTrue(metadata.is_deleted)


if __name__ == "__main__":
    unittest.main()
