import sqlite3


class GroupRepository:

    def __init__(self, database):
        self.database = database

    def create_group(self, name, leader_id):
        name = " ".join(name.split())

        if not 2 <= len(name) <= 64:
            raise ValueError("Emri i grupit duhet të ketë 2–64 karaktere.")

        try:
            with self.database.connection() as connection:
                group_id = connection.execute(
                    "INSERT INTO local_groups (name, leader_id) VALUES (?, ?)",
                    (name, leader_id),
                ).lastrowid
                connection.execute(
                    "INSERT INTO group_members (group_id, user_id) VALUES (?, ?)",
                    (group_id, leader_id),
                )
        except sqlite3.IntegrityError as error:
            raise ValueError("Ky grup ekziston tashmë.") from error

        return group_id

    def delete_group(self, group_id):
        with self.database.connection() as connection:
            # subject_id nuk ka çelës të jashtëm, prandaj lejet hiqen këtu.
            connection.execute(
                """
                DELETE FROM folder_permissions
                WHERE subject_type = 'group' AND subject_id = ?
                """,
                (group_id,),
            )
            connection.execute(
                "DELETE FROM local_groups WHERE group_id = ?", (group_id,)
            )

    def get_by_id(self, group_id):
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM local_groups WHERE group_id = ?", (group_id,)
            ).fetchone()

        return dict(row) if row else None

    def get_by_name(self, name):
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM local_groups WHERE name = ?",
                (" ".join(name.split()),),
            ).fetchone()

        return dict(row) if row else None

    def list_groups(self):
        with self.database.connection() as connection:
            groups = [
                dict(row, members=[])
                for row in connection.execute("""
                    SELECT g.*, u.username AS leader
                    FROM local_groups g JOIN users u ON u.user_id = g.leader_id
                    ORDER BY g.name
                """)
            ]
            members = connection.execute("""
                SELECT m.group_id, m.user_id, u.username
                FROM group_members m JOIN users u ON u.user_id = m.user_id
                ORDER BY u.username
            """).fetchall()

        by_id = {group["group_id"]: group for group in groups}

        for member in members:
            if member["group_id"] in by_id:
                by_id[member["group_id"]]["members"].append(dict(member))

        return groups

    def add_member(self, group_id, user_id):
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO group_members (group_id, user_id)
                VALUES (?, ?)
                """,
                (group_id, user_id),
            )

    def remove_member(self, group_id, user_id):
        with self.database.connection() as connection:
            return (
                connection.execute(
                    "DELETE FROM group_members WHERE group_id = ? AND user_id = ?",
                    (group_id, user_id),
                ).rowcount
                > 0
            )
