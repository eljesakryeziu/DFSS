
import io
import os
import unittest

from datetime import datetime, timedelta

from src.files.file_service import FileService


class TestFileService(unittest.TestCase):

    def setUp(self):
        self.service = FileService("storage/test_uploads")

    def tearDown(self):
        # Pastrimi i fajllave testues
        for file_id in list(self.service.files.keys()):
            file_path = os.path.join(
                self.service.storage_path,
                file_id
            )

            if os.path.exists(file_path):
                os.remove(file_path)

            self.service.repository.delete(file_id)

        if os.path.exists(self.service.storage_path):
            if not os.listdir(self.service.storage_path):
                os.rmdir(self.service.storage_path)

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
            filename="raporti"
        )

        self.assertEqual(len(results), 1)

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
        file_path = os.path.join(
            self.service.storage_path,
            metadata.file_id
        )

        self.assertFalse(os.path.exists(file_path))


if __name__ == "__main__":
    unittest.main()
