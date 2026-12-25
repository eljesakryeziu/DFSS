from src.admin.audit_log import AuditLog


class AdminService:

    def __init__(self):
        self.audit_log = AuditLog()

    # Marrja e te gjitha regjistrimeve
    def get_audit_logs(self):
        return self.audit_log.get_all()

    # Kerkimi i regjistrimeve sipas perdoruesit
    def get_user_audit_logs(self, username):
        return self.audit_log.get_by_user(username)

    # Marrja e statistikave te fajllave
    def get_file_statistics(self, file_service):

        files = list(file_service.files.values())

        total_files = len(files)

        deleted_files = sum(
            1 for file in files if file.is_deleted
        )

        active_files = total_files - deleted_files

        total_size = sum(
            file.file_size for file in files if not file.is_deleted
        )

        return {
            "total_files": total_files,
            "active_files": active_files,
            "deleted_files": deleted_files,
            "total_size": total_size
        }