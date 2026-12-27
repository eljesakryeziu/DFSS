import secrets
import sqlite3
import time

from flask import (
    Blueprint,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from src.auth.auth_guard import csrf_token_is_valid

from src.auth.services import identity_provider, user_repository
from src.files.file_routes import file_service

auth_bp = Blueprint("auth", __name__)

# Emra që auditimi i përdor për veprimet e sistemit.
RESERVED_USERNAMES = {"system", "unknown"}


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    error = None
    username = ""
    status_code = 200

    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)

    if request.method == "POST":
        expected_token = session["csrf_token"]
        submitted_token = request.form.get("csrf_token", "")

        token_is_valid = secrets.compare_digest(
            expected_token.encode("utf-8"), submitted_token.encode("utf-8")
        )

        if not token_is_valid:
            return (
                render_template(
                    "auth/login.html",
                    error="Kërkesa skadoi. Provojeni përsëri.",
                    username="",
                    csrf_token=session["csrf_token"],
                ),
                400,
            )

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or len(username) > 64 or not password or len(password) > 1024:
            error = "Emri i përdoruesit ose fjalëkalimi nuk është i saktë."
            status_code = 401

        else:
            user = identity_provider.authenticate(username, password)

            if user is not None and user["is_active"] == 1:
                # Pastrohet sesioni i mëparshëm.
                session.clear()

                session.permanent = True
                session["user_id"] = user["user_id"]
                session["csrf_token"] = secrets.token_urlsafe(32)
                session["last_activity"] = time.time()

                file_service.audit_log.record(user["username"], "LOGIN")

                return redirect(url_for("files.files_page"))

            # Emri i panjohur nuk regjistrohet: mund të jetë fjalëkalim i
            # shkruar gabimisht në fushën e emrit.
            known_user = user_repository.get_by_username(username)
            file_service.audit_log.record(
                known_user["username"] if known_user else "unknown", "LOGIN_FAILED"
            )

            # Gjendja tregohet vetëm kur fjalëkalimi është i saktë.
            error = (
                "Llogaria nuk është aktive. Administratori duhet ta aktivizojë."
                if user is not None
                else "Emri i përdoruesit ose fjalëkalimi nuk është i saktë."
            )
            status_code = 401

    return (
        render_template(
            "auth/login.html",
            error=error,
            username=username,
            csrf_token=session["csrf_token"],
        ),
        status_code,
    )


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Kërkesë për llogari: gjithmonë rol user, joaktive deri te miratimi."""
    error = None
    username = ""

    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")

        if not csrf_token_is_valid():
            error = "Kërkesa skadoi. Provojeni përsëri."
        elif password != request.form.get("confirmation", ""):
            error = "Fjalëkalimet nuk përputhen."
        elif len(password) > 1024:
            error = "Fjalëkalimi është shumë i gjatë."
        elif username in RESERVED_USERNAMES:
            error = "Ky emër përdoruesi është i zënë."
        else:
            try:
                user_repository.create_user(username, password, is_active=False)
            except ValueError as invalid:
                error = str(invalid)
            except sqlite3.IntegrityError:
                error = "Ky emër përdoruesi është i zënë."
            else:
                file_service.audit_log.record(username, "REGISTER")
                flash(
                    "Llogaria u krijua. Mund të hysh pasi ta aktivizojë "
                    "administratori."
                )

                return redirect(url_for("auth.login"))

    return (
        render_template("auth/register.html", error=error, username=username),
        400 if error else 200,
    )


# CSRF dhe sesioni kontrollohen te auth_guard.
@auth_bp.route("/logout", methods=["POST"])
def logout():
    file_service.audit_log.record(g.current_user["username"], "LOGOUT")
    session.clear()

    return redirect(url_for("home"))
