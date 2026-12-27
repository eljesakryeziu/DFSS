import sqlite3
from getpass import getpass

from src.auth.user_repository import UserRepository


def main():
    username = input("Emri i përdoruesit: ").strip()

    role = (
        input("Roli (user, leader, data_officer, admin) [admin]: ").strip()
        or "admin"
    )

    password = getpass("Fjalëkalimi (së paku 12 karaktere): ")
    confirmation = getpass("Përsërite fjalëkalimin: ")

    if password != confirmation:
        print("Fjalëkalimet nuk përputhen.")
        return

    repository = UserRepository()

    try:
        user_id = repository.create_user(
            username=username, password=password, role=role
        )
    except ValueError as error:
        print(error)
        return
    except sqlite3.IntegrityError:
        print("Ky emër përdoruesi ekziston tashmë.")
        return

    print(f"Llogaria ({role}) u krijua me sukses. ID: {user_id}")


if __name__ == "__main__":
    main()
