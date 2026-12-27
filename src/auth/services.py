"""Objektet e përbashkëta të modulit të identifikimit dhe autorizimit."""

from src.auth.access_service import UserAccess
from src.auth.database import AuthDatabase
from src.auth.folder_repository import FolderRepository
from src.auth.group_repository import GroupRepository
from src.auth.identity_provider import create_identity_provider
from src.auth.user_repository import UserRepository

user_repository = UserRepository()
auth_database = AuthDatabase(user_repository.database_path)
group_repository = GroupRepository(auth_database)
folder_repository = FolderRepository(auth_database)
identity_provider = create_identity_provider(user_repository)


def get_access(user):
    return UserAccess(user, folder_repository)
