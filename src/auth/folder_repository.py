import sqlite3
import uuid
from datetime import datetime


class FolderRepository:

    PERMISSIONS = {"read", "write"}

    def __init__(self, database):
        self.database = database

    def create_folder(self, name, owner_id, parent_id=None):
        name = " ".join(name.split())

        if not 1 <= len(name) <= 100 or "/" in name or "\\" in name:
            raise ValueError(
                "Emri i dosjes duhet të ketë 1–100 karaktere, pa / ose \\."
            )

        folder_id = str(uuid.uuid4())

        try:
            with self.database.connection() as connection:
                connection.execute(
                    """
                    INSERT INTO folders
                        (folder_id, name, owner_id, parent_id, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        folder_id,
                        name,
                        owner_id,
                        parent_id,
                        datetime.now().isoformat(),
                    ),
                )
        except sqlite3.IntegrityError as error:
            raise ValueError("Një dosje me këtë emër ekziston tashmë.") from error

        return folder_id

    def delete_folder(self, folder_id):
        """Fshin dosjen vetëm kur nuk ka nëndosje."""
        try:
            with self.database.connection() as connection:
                connection.execute(
                    "DELETE FROM folders WHERE folder_id = ?", (folder_id,)
                )
        except sqlite3.IntegrityError as error:
            raise ValueError("Dosja përmban nëndosje.") from error

    def list_folders(self):
        with self.database.connection() as connection:
            rows = connection.execute("""
                SELECT f.*, u.username AS owner, g.name AS unit
                FROM folders f
                JOIN users u ON u.user_id = f.owner_id
                LEFT JOIN local_groups g ON g.group_id = f.unit_group_id
            """).fetchall()

        return [dict(row) for row in rows]

    def set_unit(self, folder_id, group_id):
        with self.database.connection() as connection:
            connection.execute(
                "UPDATE folders SET unit_group_id = ? WHERE folder_id = ?",
                (group_id, folder_id),
            )

    def get_led_folder_ids(self, user_id):
        """Dosjet e caktuara te njësitë që i drejton përdoruesi."""
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT f.folder_id FROM folders f
                JOIN local_groups g ON g.group_id = f.unit_group_id
                WHERE g.leader_id = ?
                """,
                (user_id,),
            ).fetchall()

        return [row["folder_id"] for row in rows]

    def grant(self, folder_id, subject_type, subject_id, permission):
        if permission not in self.PERMISSIONS:
            raise ValueError("Leja duhet të jetë read ose write.")

        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO folder_permissions
                    (folder_id, subject_type, subject_id, permission)
                VALUES (?, ?, ?, ?)
                """,
                (folder_id, subject_type, subject_id, permission),
            )

    def revoke(self, folder_id, subject_type, subject_id):
        with self.database.connection() as connection:
            return (
                connection.execute(
                    """
                    DELETE FROM folder_permissions
                    WHERE folder_id = ? AND subject_type = ? AND subject_id = ?
                    """,
                    (folder_id, subject_type, subject_id),
                ).rowcount
                > 0
            )

    def list_grants(self, folder_id):
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT p.*, COALESCE(u.username, g.name) AS subject_name
                FROM folder_permissions p
                LEFT JOIN users u
                    ON p.subject_type = 'user' AND u.user_id = p.subject_id
                LEFT JOIN local_groups g
                    ON p.subject_type = 'group' AND g.group_id = p.subject_id
                WHERE p.folder_id = ?
                ORDER BY p.subject_type, subject_name
                """,
                (folder_id,),
            ).fetchall()

        return [dict(row) for row in rows]

    def get_direct_grants(self, user_id):
        """Lejet e dhëna drejtpërdrejt ose përmes grupeve, pa trashëgimi."""
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT folder_id, permission FROM folder_permissions
                WHERE (subject_type = 'user' AND subject_id = :user_id)
                   OR (subject_type = 'group' AND subject_id IN (
                        SELECT group_id FROM group_members
                        WHERE user_id = :user_id
                   ))
                """,
                {"user_id": user_id},
            ).fetchall()

        return [(row["folder_id"], row["permission"]) for row in rows]
