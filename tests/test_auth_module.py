"""Teste të integrimit për identifikimin, lejet, rolet dhe kuotat.

DFSS_STORAGE_DIR vendoset para importit të aplikacionit, prandaj testet
përdorin vetëm një folder të përkohshëm dhe jo storage/.
"""

import io
import os
import re
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

TEMP_DIR = tempfile.TemporaryDirectory(prefix="dfss_auth_test_")
os.environ["DFSS_STORAGE_DIR"] = TEMP_DIR.name
os.environ["DFSS_SECRET_KEY"] = "vetem-per-teste"
os.environ.pop("DFSS_AUTH_PROVIDER", None)

import app as app_module  # noqa: E402
from src.auth import services  # noqa: E402
from src.auth.identity_provider import create_identity_provider  # noqa: E402
from src.auth.quota_service import QuotaExceeded  # noqa: E402
from src.files.file_routes import file_service, quota_service  # noqa: E402
from src.files.metadata_repository import MetadataRepository  # noqa: E402

PASSWORD = "fjalekalim-testues"
flask_app = app_module.app
users = services.user_repository


class AuthTestCase(unittest.TestCase):

    def setUp(self):
        # Mbrojtje: testet nuk fshijnë asgjë jashtë folderit të përkohshëm.
        for path in (
            users.database_path,
            services.auth_database.database_path,
            file_service.repository.database_path,
            file_service.audit_log.database_path,
            file_service.storage_path,
        ):
            self.assertTrue(str(path).startswith(TEMP_DIR.name))

        with services.auth_database.connection() as connection:
            for table in (
                "quota_reservations",
                "folder_permissions",
                "group_members",
                "local_groups",
                "folders",
                "users",
            ):
                connection.execute(f"DELETE FROM {table}")

        for database, table in (
            (file_service.repository.database_path, "files"),
            (file_service.audit_log.database_path, "audit_logs"),
        ):
            connection = sqlite3.connect(database)
            connection.execute(f"DELETE FROM {table}")
            connection.commit()
            connection.close()

        file_service.files.clear()

        for stored in Path(file_service.storage_path).iterdir():
            stored.unlink()

        self.ids = {
            name: users.create_user(name, PASSWORD, role)
            for name, role in (
                ("shefi", "admin"),
                ("ana", "user"),
                ("beni", "user"),
                ("cela", "user"),
                ("lideri", "leader"),
            )
        }

    # --- ndihmës

    def login(self, username, password=PASSWORD):
        client = flask_app.test_client()
        page = client.get("/auth/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token"\s+value="([^"]+)"', page).group(1)
        client.login_response = client.post(
            "/auth/login",
            data={"csrf_token": token, "username": username, "password": password},
        )

        with client.session_transaction() as session:
            client.token = session.get("csrf_token", "")

        return client

    def send(self, client, method, url, **data):
        return client.open(
            url, method=method, data=data, headers={"X-CSRF-Token": client.token}
        )

    def upload(self, client, name="a.txt", content=b"permbajtje", **data):
        return self.send(
            client, "POST", "/files/upload", file=(io.BytesIO(content), name), **data
        )

    def upload_id(self, client, **data):
        response = self.upload(client, **data)
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.json["file_id"]

    def folder(self, client, name="Projekti", **data):
        response = self.send(client, "POST", "/folders/", name=name, **data)
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.json["folder_id"]

    def grant(self, client, folder, name, permission, subject_type="user"):
        return self.send(
            client,
            "POST",
            f"/folders/{folder}/permissions",
            subject_type=subject_type,
            subject_name=name,
            permission=permission,
        )

    def statuses(self, client, file_id):
        """Shkarkim, fshirje, rikthim - me URL të drejtpërdrejta."""
        return [
            client.get(f"/files/download/{file_id}", buffered=True).status_code,
            self.send(client, "DELETE", f"/files/delete/{file_id}").status_code,
            self.send(client, "POST", f"/files/restore/{file_id}").status_code,
        ]

    def actions(self):
        return [
            (log["username"], log["action"])
            for log in file_service.audit_log.get_all()
        ]


class TestLogin(AuthTestCase):

    def test_correct_login(self):
        client = self.login("ANA")
        self.assertEqual(client.login_response.status_code, 302)
        self.assertEqual(client.login_response.location, "/files/")
        self.assertEqual(client.get("/files/").status_code, 200)

    def test_wrong_password_and_unknown_user_look_the_same(self):
        wrong = self.login("ana", "gabim-gabim-gabim").login_response
        unknown = self.login("askushi", "gabim-gabim-gabim").login_response
        self.assertEqual((wrong.status_code, unknown.status_code), (401, 401))

        message = "Emri i përdoruesit ose fjalëkalimi nuk është i saktë."
        self.assertIn(message, wrong.get_data(as_text=True))
        self.assertIn(message, unknown.get_data(as_text=True))
        # Emri i panjohur nuk shkruhet në auditim.
        self.assertCountEqual(
            self.actions(), [("ana", "LOGIN_FAILED"), ("unknown", "LOGIN_FAILED")]
        )

    def test_inactive_user_cannot_login(self):
        users.set_active(self.ids["ana"], False)
        self.assertEqual(self.login("ana").login_response.status_code, 401)

    def test_deactivation_ends_an_open_session(self):
        client = self.login("ana")
        users.set_active(self.ids["ana"], False)
        self.assertEqual(client.get("/files/").location, "/auth/login")
        self.assertEqual(self.upload(client).status_code, 401)

    def test_unsupported_provider_is_refused(self):
        with patch.dict(os.environ, {"DFSS_AUTH_PROVIDER": "ldap"}):
            with self.assertRaises(RuntimeError):
                create_identity_provider(users)


class TestRegistration(AuthTestCase):

    def register(self, username="dita", password=PASSWORD, **data):
        client = flask_app.test_client()
        client.get("/auth/register")

        with client.session_transaction() as session:
            token = session["csrf_token"]

        form = {"csrf_token": token, "username": username, "password": password}
        form["confirmation"] = password
        return client, client.post("/auth/register", data={**form, **data})

    def test_home_page_is_public(self):
        page = flask_app.test_client().get("/").get_data(as_text=True)
        self.assertIn("/auth/login", page)
        self.assertIn("/auth/register", page)

    def test_new_account_waits_for_admin(self):
        # Roli dhe gjendja nga formulari nuk merren parasysh.
        client, response = self.register("Dita", role="admin", is_active="1")
        self.assertEqual(response.location, "/auth/login")
        self.assertIn("u krijua", client.get("/auth/login").get_data(as_text=True))

        user = users.get_by_username("dita")
        self.assertEqual((user["role"], user["is_active"]), ("user", 0))

        refused = self.login("dita").login_response
        self.assertEqual(refused.status_code, 401)
        self.assertIn("nuk është aktive", refused.get_data(as_text=True))

        url = f"/accounts/{user['user_id']}/active"
        self.send(self.login("shefi"), "POST", url, value="1")
        self.assertEqual(self.login("dita").get("/files/").status_code, 200)

    def test_invalid_registrations(self):
        for data in (
            {"username": "ANA"},
            {"username": "ab"},
            {"username": "system"},
            {"password": "shkurt"},
            {"confirmation": "tjeter-fjalekalim"},
            {"csrf_token": "i-gabuar"},
        ):
            with self.subTest(data=data):
                self.assertEqual(self.register(**data)[1].status_code, 400)

        self.assertEqual(len(users.list_users()), 5)


class TestSession(AuthTestCase):

    def test_every_non_public_route_requires_login(self):
        client = flask_app.test_client()
        public = {"static", "home", "auth.login", "auth.register"}
        checked = 0

        for rule in flask_app.url_map.iter_rules():
            if rule.endpoint in public:
                continue

            url = re.sub(r"<int:\w+>", "1", rule.rule)
            url = re.sub(r"<\w+>", "x", url)

            for method in rule.methods - {"HEAD", "OPTIONS"}:
                with self.subTest(method=method, url=url):
                    response = client.open(url, method=method)

                    if rule.endpoint == "auth.logout":
                        self.assertEqual(response.location, "/")
                    elif method == "GET":
                        self.assertEqual(response.location, "/auth/login")
                    else:
                        self.assertEqual(response.status_code, 401)

                    checked += 1

        self.assertGreater(checked, 15)

    def test_expires_after_30_idle_minutes(self):
        client = self.login("ana")
        start = time.time()

        with patch("src.auth.auth_guard.time.time") as clock:
            clock.return_value = start + 29 * 60
            self.assertEqual(client.get("/files/").status_code, 200)
            # Aktiviteti e zgjat afatin.
            clock.return_value = start + 58 * 60
            self.assertEqual(client.get("/files/").status_code, 200)
            clock.return_value = start + 88 * 60
            self.assertEqual(client.get("/files/").location, "/auth/login")

    def test_background_refresh_does_not_extend_session(self):
        client = self.login("shefi")
        start = time.time()
        background = {"X-DFSS-Background": "1"}

        with patch("src.auth.auth_guard.time.time") as clock:
            for minute in (10, 20, 29):
                clock.return_value = start + minute * 60
                response = client.get("/admin/", headers=background)
                self.assertEqual(response.status_code, 200)

            clock.return_value = start + 31 * 60
            response = client.get("/admin/", headers=background)
            self.assertEqual(response.location, "/auth/login")

    def test_logout(self):
        client = self.login("ana")
        self.assertEqual(client.get("/auth/logout").status_code, 405)
        self.assertEqual(client.post("/auth/logout").status_code, 400)
        self.assertEqual(client.get("/files/").status_code, 200)

        response = client.post("/auth/logout", data={"csrf_token": client.token})
        self.assertEqual(response.location, "/")
        self.assertEqual(client.get("/files/").location, "/auth/login")

    def test_pages_are_not_cached(self):
        response = self.login("ana").get("/files/")
        self.assertEqual(response.headers["Cache-Control"], "no-store")


class TestCsrf(AuthTestCase):

    def test_every_changing_route_requires_token(self):
        client = self.login("shefi")
        checked = 0

        for rule in flask_app.url_map.iter_rules():
            url = re.sub(r"<int:\w+>", "1", rule.rule)
            url = re.sub(r"<\w+>", "x", url)

            for method in rule.methods & {"POST", "PUT", "PATCH", "DELETE"}:
                for headers in ({}, {"X-CSRF-Token": "i-gabuar"}):
                    with self.subTest(method=method, url=url, headers=headers):
                        response = client.open(url, method=method, headers=headers)
                        self.assertEqual(response.status_code, 400)
                        checked += 1

        self.assertGreater(checked, 20)

    def test_form_field_is_accepted(self):
        client = self.login("ana")
        response = client.post(
            "/files/upload",
            data={"csrf_token": client.token, "file": (io.BytesIO(b"x"), "x.txt")},
        )
        self.assertEqual(response.status_code, 201)


class TestIsolation(AuthTestCase):

    def test_owner_field_is_ignored(self):
        response = self.upload(self.login("ana"), owner="beni")
        self.assertEqual(response.json["owner"], "ana")

    def test_users_are_isolated(self):
        ana, beni = self.login("ana"), self.login("beni")
        file_id = self.upload_id(ana, name="sekret.txt")

        page = beni.get("/files/?filename=sekret&owner=ana").get_data(as_text=True)
        self.assertNotIn(file_id, page)
        self.assertEqual(self.statuses(beni, file_id), [403, 403, 403])

        # Koshi
        self.send(ana, "DELETE", f"/files/delete/{file_id}")
        trash = "/files/?view=trash"
        self.assertIn(file_id, ana.get(trash).get_data(as_text=True))
        self.assertNotIn(file_id, beni.get(trash).get_data(as_text=True))
        self.assertEqual(self.statuses(beni, file_id), [403, 403, 403])
        self.assertTrue(file_service.files[file_id].is_deleted)
        self.assertIn(("beni", "ACCESS_DENIED"), self.actions())

    def test_owner_can_use_own_file(self):
        ana = self.login("ana")
        file_id = self.upload_id(ana, content=b"abc")

        with ana.get(f"/files/download/{file_id}") as response:
            self.assertEqual(response.data, b"abc")

        self.assertEqual(self.statuses(ana, file_id), [200, 200, 200])

    def test_admin_does_not_read_content(self):
        file_id = self.upload_id(self.login("ana"))
        admin = self.login("shefi")
        self.assertEqual(self.statuses(admin, file_id), [403, 403, 403])
        self.assertNotIn(file_id, admin.get("/files/").get_data(as_text=True))
        self.assertEqual(admin.get("/admin/").status_code, 200)


class TestSharing(AuthTestCase):

    def setUp(self):
        super().setUp()
        self.ana, self.beni = self.login("ana"), self.login("beni")
        self.shared = self.folder(self.ana)
        self.file_id = self.upload_id(self.ana, folder_id=self.shared)

    def revoke(self, name, subject_type="user", subject_id=None):
        return self.send(
            self.ana,
            "DELETE",
            f"/folders/{self.shared}/permissions/{subject_type}/"
            f"{subject_id or self.ids[name]}",
        )

    def test_read_permission(self):
        self.assertEqual(self.statuses(self.beni, self.file_id), [403, 403, 403])
        self.assertEqual(
            self.grant(self.ana, self.shared, "beni", "read").status_code, 200
        )

        self.assertIn(self.file_id, self.beni.get("/files/").get_data(as_text=True))
        self.assertEqual(self.statuses(self.beni, self.file_id), [200, 403, 403])
        self.assertEqual(
            self.upload(self.beni, folder_id=self.shared).status_code, 403
        )

    def test_write_permission_audits_the_actor(self):
        self.grant(self.ana, self.shared, "beni", "write")
        self.assertEqual(self.statuses(self.beni, self.file_id), [200, 200, 200])

        for action in ("DOWNLOAD", "DELETE", "RESTORE"):
            self.assertIn(("beni", action), self.actions())

        # Pronari i skedarit nuk ndryshon.
        self.assertEqual(file_service.files[self.file_id].owner, "ana")
        self.assertEqual(self.upload(self.beni, folder_id=self.shared).status_code, 201)

    def test_writer_cannot_share_or_delete_folder(self):
        self.grant(self.ana, self.shared, "beni", "write")
        self.assertEqual(
            self.grant(self.beni, self.shared, "cela", "read").status_code, 403
        )
        self.assertEqual(
            self.send(self.beni, "DELETE", f"/folders/{self.shared}").status_code, 403
        )

    def test_revoke_takes_effect_immediately(self):
        self.grant(self.ana, self.shared, "beni", "write")
        own = self.upload_id(self.beni, name="imja.txt", folder_id=self.shared)
        self.assertEqual(self.revoke("beni").status_code, 200)

        self.assertEqual(self.statuses(self.beni, self.file_id), [403, 403, 403])
        self.assertEqual(
            self.upload(self.beni, folder_id=self.shared).status_code, 403
        )
        # Skedari i vet mbetet i tij.
        self.assertEqual(self.statuses(self.beni, own), [200, 200, 200])
        self.assertEqual(self.revoke("beni").status_code, 404)

    def test_opening_folder_without_permission_is_refused_and_logged(self):
        """AT-02: mesazhi i saktë i FR-02 dhe regjistrimi i tentimit."""
        message = "Nuk keni leje për këtë veprim"
        response = self.beni.get(f"/files/?folder={self.shared}")
        self.assertEqual(response.status_code, 403)
        self.assertIn(message, response.get_data(as_text=True))
        self.assertIn(("beni", "ACCESS_DENIED"), self.actions())

        response = self.beni.get(f"/files/download/{self.file_id}")
        self.assertEqual(response.json["error"], message)

    def test_missing_objects_return_404(self):
        self.assertEqual(self.beni.get("/files/?folder=x").status_code, 404)
        self.assertEqual(self.statuses(self.beni, "x")[:2], [404, 404])
        self.assertEqual(self.upload(self.beni, folder_id="x").status_code, 404)

    def test_unit_leader_manages_permissions(self):
        leader = self.login("lideri")
        self.send(leader, "POST", "/groups/", name="Financat")
        child = self.folder(self.ana, "Brenda", parent_id=self.shared)
        unit_url = f"/folders/{self.shared}/unit"

        # Pa caktim nga pronari, udhëheqësi nuk ka qasje dhe s'e merr dot vetë.
        self.assertEqual(self.statuses(leader, self.file_id), [403, 403, 403])
        self.assertEqual(
            self.send(leader, "POST", unit_url, unit="Financat").status_code, 403
        )

        response = self.send(self.ana, "POST", unit_url, unit="Financat")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.grant(leader, child, "beni", "read").status_code, 200)
        self.assertEqual(self.beni.get(f"/files/?folder={child}").status_code, 200)
        self.assertEqual(
            self.send(leader, "DELETE", f"/folders/{child}").status_code, 403
        )

        # Me humbjen e rolit humbet edhe menaxhimi.
        users.set_role(self.ids["lideri"], "user")
        self.assertEqual(self.grant(leader, child, "cela", "read").status_code, 403)

    def test_admin_leading_a_unit_gets_no_content(self):
        admin = self.login("shefi")
        self.send(admin, "POST", "/groups/", name="IT")
        self.send(self.ana, "POST", f"/folders/{self.shared}/unit", unit="IT")
        self.assertEqual(self.statuses(admin, self.file_id), [403, 403, 403])

    def test_downgrade_replaces_permission(self):
        self.grant(self.ana, self.shared, "beni", "write")
        self.grant(self.ana, self.shared, "beni", "read")
        self.assertEqual(self.statuses(self.beni, self.file_id), [200, 403, 403])

    def test_inheritance_goes_down_only(self):
        child = self.folder(self.ana, "Brenda", parent_id=self.shared)
        child_file = self.upload_id(self.ana, folder_id=child)

        self.grant(self.ana, child, "cela", "read")
        cela = self.login("cela")
        for file_id, status in ((child_file, 200), (self.file_id, 403)):
            response = cela.get(f"/files/download/{file_id}", buffered=True)
            self.assertEqual(response.status_code, status)

        # Emri i dosjes prind nuk i zbulohet.
        self.assertNotIn("Projekti", cela.get("/folders/").get_data(as_text=True))

        self.grant(self.ana, self.shared, "beni", "write")
        self.assertEqual(self.statuses(self.beni, child_file), [200, 200, 200])

    def test_group_permission(self):
        leader = self.login("lideri")
        group_id = self.send(leader, "POST", "/groups/", name="Ekipi").json["group_id"]
        members = f"/groups/{group_id}/members"
        self.send(leader, "POST", members, username="beni")
        response = self.grant(self.ana, self.shared, "Ekipi", "read", "group")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.statuses(self.beni, self.file_id), [200, 403, 403])

        # Largimi nga grupi
        self.send(leader, "DELETE", f"{members}/{self.ids['beni']}")
        self.assertEqual(self.statuses(self.beni, self.file_id), [403, 403, 403])

        # Heqja e lejes së grupit
        self.send(leader, "POST", members, username="beni")
        self.assertEqual(
            self.revoke(None, "group", group_id).status_code, 200
        )
        self.assertEqual(self.statuses(self.beni, self.file_id), [403, 403, 403])

        # Fshirja e grupit heq edhe lejet
        self.grant(self.ana, self.shared, "Ekipi", "read", "group")
        self.send(leader, "DELETE", f"/groups/{group_id}")
        self.assertEqual(services.folder_repository.list_grants(self.shared), [])

    def test_group_management_is_restricted(self):
        self.assertEqual(
            self.send(self.ana, "POST", "/groups/", name="Imi").status_code, 403
        )
        admin, leader = self.login("shefi"), self.login("lideri")
        group_id = self.send(admin, "POST", "/groups/", name="Admin").json["group_id"]

        for client in (leader, self.ana):
            response = self.send(
                client, "POST", f"/groups/{group_id}/members", username="ana"
            )
            self.assertEqual(response.status_code, 403)

    def test_folder_with_content_is_not_deleted(self):
        url = f"/folders/{self.shared}"
        self.assertEqual(self.send(self.ana, "DELETE", url).status_code, 409)
        self.send(self.ana, "DELETE", f"/files/delete/{self.file_id}")
        self.assertEqual(self.send(self.ana, "DELETE", url).status_code, 409)

        parent = self.folder(self.ana, "Prindi")
        child = self.folder(self.ana, "Femija", parent_id=parent)
        self.assertEqual(
            self.send(self.ana, "DELETE", f"/folders/{parent}").status_code, 409
        )
        self.assertEqual(
            self.send(self.ana, "DELETE", f"/folders/{child}").status_code, 200
        )

    def test_invalid_grants(self):
        for name, permission, kind, status in (
            ("askushi", "read", "user", 404),
            ("beni", "owner", "user", 400),
            ("ana", "read", "user", 400),
            ("beni", "read", "tjeter", 400),
        ):
            response = self.grant(self.ana, self.shared, name, permission, kind)
            self.assertEqual(response.status_code, status)

    def test_names_are_escaped(self):
        self.folder(self.ana, "<script>x()")
        for url in ("/folders/", "/files/"):
            page = self.ana.get(url).get_data(as_text=True)
            self.assertNotIn("<script>x()", page)


class TestRoles(AuthTestCase):

    def change(self, client, name, field, value):
        return self.send(
            client, "POST", f"/accounts/{self.ids[name]}/{field}", value=value
        )

    def test_only_admin_opens_admin_pages(self):
        for name in ("ana", "lideri"):
            client = self.login(name)
            self.assertEqual(client.get("/admin/").status_code, 403)
            self.assertEqual(client.get("/accounts/").status_code, 403)

        admin = self.login("shefi")
        self.assertEqual(admin.get("/admin/").status_code, 200)
        page = admin.get("/accounts/").get_data(as_text=True)
        self.assertIn("beni", page)
        self.assertNotIn("scrypt", page)

    def test_user_cannot_promote_or_raise_quota(self):
        ana = self.login("ana")
        self.assertEqual(self.change(ana, "ana", "role", "admin").status_code, 403)
        self.assertEqual(self.change(ana, "ana", "quota", "999").status_code, 403)
        user = users.get_by_username("ana")
        self.assertEqual((user["role"], user["quota_bytes"]), ("user", 10**10))

    def test_role_change_applies_to_open_session(self):
        admin, ana = self.login("shefi"), self.login("ana")
        self.assertEqual(self.change(admin, "ana", "role", "admin").status_code, 200)
        self.assertEqual(ana.get("/admin/").status_code, 200)
        self.assertEqual(self.change(ana, "shefi", "role", "user").status_code, 200)
        self.assertEqual(admin.get("/admin/").status_code, 403)

    def test_last_admin_is_kept(self):
        admin = self.login("shefi")
        self.assertEqual(self.change(admin, "shefi", "role", "user").status_code, 400)
        self.assertEqual(self.change(admin, "shefi", "active", "0").status_code, 400)

    def test_invalid_values(self):
        admin = self.login("shefi")
        for field, value in (
            ("role", "root"),
            ("quota", "-1"),
            ("quota", "NaN"),
            ("quota", "9" * 16),
            ("active", "2"),
        ):
            with self.subTest(field=field, value=value):
                self.assertEqual(
                    self.change(admin, "ana", field, value).status_code, 400
                )


class TestQuota(AuthTestCase):

    def usage(self, name="ana"):
        return quota_service.get_usage(users.get_by_username(name))["used"]

    def assert_nothing_left(self):
        self.assertEqual(self.usage(), 0)
        self.assertEqual(file_service.files, {})
        self.assertEqual(file_service.repository.get_all(), [])
        self.assertEqual(os.listdir(file_service.storage_path), [])

        with services.auth_database.connection() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM quota_reservations"
            ).fetchone()[0]

        self.assertEqual(count, 0)

    def test_exact_limit_and_trash(self):
        users.set_quota(self.ids["ana"], 10)
        ana = self.login("ana")
        file_id = self.upload_id(ana, content=b"x" * 10)
        self.assertEqual(self.upload(ana, content=b"y").status_code, 413)

        # Koshi llogaritet deri në fshirjen përfundimtare.
        self.send(ana, "DELETE", f"/files/delete/{file_id}")
        self.assertEqual(self.usage(), 10)
        self.assertEqual(self.upload(ana, content=b"y").status_code, 413)

        metadata = file_service.files[file_id]
        metadata.retention_until = metadata.upload_date
        file_service.repository.save(metadata)
        file_service.check_retention()
        self.assert_nothing_left()
        self.assertEqual(self.upload(ana, content=b"y").status_code, 201)

    def test_large_body_is_refused_early(self):
        users.set_quota(self.ids["ana"], 10)
        ana = self.login("ana")

        with patch.object(file_service, "upload_file") as upload_file:
            response = self.upload(ana, content=b"x" * (2 * 1024 * 1024))

        self.assertEqual(response.status_code, 413)
        self.assertIn("error", response.json)
        upload_file.assert_not_called()

    def test_shared_upload_uses_uploaders_quota(self):
        ana, beni = self.login("ana"), self.login("beni")
        folder = self.folder(ana)
        self.grant(ana, folder, "beni", "write")
        self.upload_id(beni, content=b"12345", folder_id=folder)
        self.assertEqual((self.usage("ana"), self.usage("beni")), (0, 5))

    def test_failed_uploads_leave_nothing(self):
        targets = (
            (file_service.repository, "save"),
            (file_service.audit_log, "record"),
            (type(file_service.nodes[0]), "store_chunk"),
        )

        for target, method in targets:
            with self.subTest(method=method):
                stream = io.BytesIO(b"123")
                stream.filename = "a.txt"

                with patch.object(target, method, side_effect=OSError("disk")):
                    with self.assertRaises(OSError):
                        file_service.upload_file(stream, "ana")

                self.assert_nothing_left()

    def test_concurrent_uploads_do_not_exceed_quota(self):
        users.set_quota(self.ids["ana"], 100)
        barrier = threading.Barrier(12)
        results = []

        def worker():
            stream = io.BytesIO(b"x" * 30)
            stream.filename = "a.txt"
            barrier.wait()

            try:
                file_service.upload_file(stream, "ana")
                results.append("ok")
            except QuotaExceeded:
                results.append("kuota")
            except Exception as error:  # raportohet nga assert-i poshtë
                results.append(repr(error))

        threads = [threading.Thread(target=worker) for _ in range(12)]
        [thread.start() for thread in threads]
        [thread.join() for thread in threads]

        # Rezervimi mund të refuzojë pak më herët, por kurrë nuk e tejkalon.
        self.assertEqual(set(results), {"ok", "kuota"})
        self.assertLessEqual(results.count("ok"), 3)
        self.assertEqual(self.usage(), 30 * results.count("ok"))

    def test_active_reservation_blocks_and_stale_one_does_not(self):
        users.set_quota(self.ids["ana"], 10)
        quota_service.reserve("ana", 8)

        with self.assertRaises(QuotaExceeded):
            quota_service.reserve("ana", 3)

        with services.auth_database.connection() as connection:
            connection.execute("UPDATE quota_reservations SET created_at = 0")

        quota_service.reserve("ana", 3)


class TestMigration(unittest.TestCase):

    def test_old_metadata_database_keeps_its_files(self):
        with tempfile.TemporaryDirectory(prefix="dfss_migrim_") as folder:
            path = os.path.join(folder, "metadata.db")
            connection = sqlite3.connect(path)
            connection.execute("""
                CREATE TABLE files (
                    file_id TEXT PRIMARY KEY, filename TEXT NOT NULL,
                    file_size INTEGER NOT NULL, file_type TEXT,
                    owner TEXT NOT NULL, upload_date TEXT NOT NULL,
                    is_deleted INTEGER DEFAULT 0, deletion_date TEXT,
                    retention_until TEXT, chunk_map TEXT
                )
            """)
            connection.execute(
                "INSERT INTO files VALUES ('id1', 'vjeter.pdf', 7, '.pdf', "
                "'user1', '2026-12-01T10:00:00', 0, NULL, NULL, '{\"a\": 1}')"
            )
            connection.commit()
            connection.close()

            MetadataRepository(path)
            repository = MetadataRepository(path)  # hera e dytë: pa ndryshim
            metadata = repository.get_by_id("id1")

        self.assertEqual(metadata.filename, "vjeter.pdf")
        self.assertEqual(metadata.chunk_map, {"a": 1})
        self.assertIsNone(metadata.folder_id)


def tearDownModule():
    TEMP_DIR.cleanup()


if __name__ == "__main__":
    unittest.main()
