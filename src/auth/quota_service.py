import time
import uuid


class QuotaExceeded(Exception):
    pass


class QuotaService:
    """Kuota personale sipas madhësisë logjike, përfshirë koshin.

    Rezervimi bëhet brenda BEGIN IMMEDIATE, prandaj dy ngarkime të
    njëkohshme nuk mund ta përdorin të njëjtën hapësirë të lirë.
    """

    # Rezervimi mbulon vetëm shkrimin në disk. Një rezervim më i vjetër ka
    # mbetur nga ndërprerja e procesit dhe nuk llogaritet.
    RESERVATION_LIFETIME = 3600

    def __init__(self, database, get_stored_bytes):
        self.database = database
        # Funksion: emri i pronarit -> bajtet e regjistruara në metadata.
        self.get_stored_bytes = get_stored_bytes

    def _reserved_bytes(self, connection, user_id):
        return connection.execute(
            """
            SELECT COALESCE(SUM(reserved_bytes), 0) FROM quota_reservations
            WHERE user_id = ? AND created_at > ?
            """,
            (user_id, time.time() - self.RESERVATION_LIFETIME),
        ).fetchone()[0]

    def get_usage(self, user):
        with self.database.connection() as connection:
            reserved = self._reserved_bytes(connection, user["user_id"])

        used = self.get_stored_bytes(user["username"]) + reserved

        return {
            "used": used,
            "quota": user["quota_bytes"],
            "remaining": max(0, user["quota_bytes"] - used),
        }

    def reserve(self, username, size):
        with self.database.connection(immediate=True) as connection:
            user = connection.execute(
                "SELECT user_id, quota_bytes FROM users WHERE username = ?",
                (username,),
            ).fetchone()

            if user is None:
                raise ValueError("Pronari i skedarit nuk ekziston.")

            connection.execute(
                "DELETE FROM quota_reservations WHERE created_at <= ?",
                (time.time() - self.RESERVATION_LIFETIME,),
            )

            used = self._reserved_bytes(
                connection, user["user_id"]
            ) + self.get_stored_bytes(username)

            if used + size > user["quota_bytes"]:
                raise QuotaExceeded("Kuota juaj nuk mjafton për këtë skedar.")

            reservation_id = str(uuid.uuid4())
            connection.execute(
                "INSERT INTO quota_reservations VALUES (?, ?, ?, ?)",
                (reservation_id, user["user_id"], size, time.time()),
            )

        return reservation_id

    def release(self, reservation_id):
        with self.database.connection() as connection:
            connection.execute(
                "DELETE FROM quota_reservations WHERE reservation_id = ?",
                (reservation_id,),
            )
