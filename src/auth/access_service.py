READ = 1
WRITE = 2
MANAGE = 3
OWNER = 4

# Teksti i kërkuar nga kriteri i pranimit të FR-02.
DENIED_MESSAGE = "Nuk keni leje për këtë veprim"

LEVELS = {"read": READ, "write": WRITE}


class UserAccess:
    """Lejet e një përdoruesi, të lexuara një herë për një kërkesë.

    READ  - shikon, kërkon dhe shkarkon skedarët e dosjes.
    WRITE - READ dhe ngarkon, fshin në kosh, rikthen, krijon nëndosje.
    MANAGE - WRITE dhe jep/heq leje: udhëheqësi, për dosjet e njësisë së vet.
    OWNER - MANAGE dhe fshin dosjen, ia cakton një njësie.

    Leja trashëgohet te nëndosjet dhe vlen leja më e lartë. Nuk ka rregulla
    mohuese. Roli admin nuk jep asnjë leje mbi përmbajtjen.
    """

    def __init__(self, user, folder_repository):
        self.user = user
        self.folders = {
            folder["folder_id"]: folder
            for folder in folder_repository.list_folders()
        }
        self.direct = {}

        for folder_id, permission in folder_repository.get_direct_grants(
            user["user_id"]
        ):
            self.direct[folder_id] = max(
                self.direct.get(folder_id, 0), LEVELS[permission]
            )

        # Vetëm roli leader; admini nuk fiton qasje edhe nëse drejton grupin.
        if user["role"] == "leader":
            for folder_id in folder_repository.get_led_folder_ids(user["user_id"]):
                self.direct[folder_id] = MANAGE

    def _chain(self, folder_id):
        while folder_id in self.folders:
            folder = self.folders[folder_id]
            yield folder
            folder_id = folder["parent_id"]

    def folder_level(self, folder_id):
        level = 0

        for folder in self._chain(folder_id):
            if folder["owner_id"] == self.user["user_id"]:
                return OWNER

            level = max(level, self.direct.get(folder["folder_id"], 0))

        return level

    def folder_path(self, folder_id):
        """Rruga e dukshme; paraardhësit pa leje nuk zbulohen."""
        names = [
            folder["name"]
            for folder in self._chain(folder_id)
            if self.folder_level(folder["folder_id"])
        ]
        return " / ".join(reversed(names))

    def file_level(self, metadata):
        # Pronari i skedarit e mban kontrollin edhe pas heqjes së lejes mbi
        # dosjen, sepse skedari vazhdon të llogaritet në kuotën e tij.
        if metadata.owner.lower() == self.user["username"].lower():
            return OWNER

        return self.folder_level(metadata.folder_id)

    def visible_folders(self):
        folders = [
            dict(
                folder,
                level=self.folder_level(folder_id),
                path=self.folder_path(folder_id),
            )
            for folder_id, folder in self.folders.items()
            if self.folder_level(folder_id)
        ]
        return sorted(
            folders, key=lambda folder: (folder["owner"], folder["path"].lower())
        )
