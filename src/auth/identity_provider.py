import os
import secrets
from abc import ABC, abstractmethod

from werkzeug.security import check_password_hash, generate_password_hash


class IdentityProvider(ABC):

    @abstractmethod
    def authenticate(self, username, password):
        """Kthen rreshtin e përdoruesit nga tabela users, ose None.

        Një ofrues AD/LDAP duhet ta verifikojë fjalëkalimin në direktori dhe
        pastaj ta kthejë rreshtin lokal, ku ruhen roli, kuota dhe is_active.
        """


class LocalIdentityProvider(IdentityProvider):

    def __init__(self, user_repository):
        self.user_repository = user_repository
        # Përdoret kur emri nuk ekziston, që kontrolli i
        # fjalëkalimit të kryhet edhe në atë rast.
        self.dummy_password_hash = generate_password_hash(secrets.token_urlsafe(32))

    def authenticate(self, username, password):
        user = self.user_repository.get_by_username(username)
        stored_hash = user["password_hash"] if user else self.dummy_password_hash
        password_is_valid = check_password_hash(stored_hash, password)

        return user if user is not None and password_is_valid else None


def create_identity_provider(user_repository):
    name = os.environ.get("DFSS_AUTH_PROVIDER", "local").lower()

    if name == "local":
        return LocalIdentityProvider(user_repository)

    # Pa kthim të heshtur te llogaritë lokale kur është kërkuar tjetër gjë.
    raise RuntimeError(
        f"DFSS_AUTH_PROVIDER='{name}' nuk mbështetet. "
        "Prototipi ka vetëm 'local'; AD/LDAP nuk është realizuar."
    )
