import secrets
import time

from flask import current_app, g, jsonify, redirect, request, session, url_for

from src.auth.access_service import DENIED_MESSAGE
from src.auth.services import user_repository
from src.files.file_routes import quota_service

# Çdo endpoint tjetër kërkon identifikim, edhe modulet e shtuara më vonë.
PUBLIC_ENDPOINTS = {"static", "home", "auth.login", "auth.register"}

ADMIN_BLUEPRINTS = ("admin.", "accounts.")

# Kërkesat automatike (p.sh. rifreskimi i panelit) duhet ta dërgojnë këtë
# header, që të mos llogariten si aktivitet i përdoruesit.
BACKGROUND_HEADER = "X-DFSS-Background"


def session_expired():
    last_activity = session.get("last_activity")
    lifetime = current_app.permanent_session_lifetime.total_seconds()

    return last_activity is None or time.time() - last_activity >= lifetime


def csrf_token_is_valid():
    expected = session.get("csrf_token")
    submitted = request.headers.get("X-CSRF-Token") or request.form.get(
        "csrf_token", ""
    )

    return bool(expected) and secrets.compare_digest(
        expected.encode("utf-8"), submitted.encode("utf-8")
    )


def protect_routes():
    endpoint = request.endpoint

    # endpoint është None kur URL-ja nuk ekziston: Flask kthen 404/405.
    if endpoint is None or endpoint in PUBLIC_ENDPOINTS:
        return None

    user_id = session.get("user_id")

    user = (
        user_repository.get_by_id(user_id)
        if user_id is not None and not session_expired()
        else None
    )

    if user is None or user["is_active"] != 1:
        session.clear()

        if endpoint == "auth.logout":
            return redirect(url_for("home"))

        if request.method in ("GET", "HEAD"):
            return redirect(url_for("auth.login"))

        return jsonify({"error": "Duhet të hyni në llogari."}), 401

    # Roli lexohet nga databaza për çdo kërkesë.
    if endpoint.startswith(ADMIN_BLUEPRINTS) and user["role"] != "admin":
        return jsonify({"error": DENIED_MESSAGE}), 403

    # Përdoruesi aktual bëhet i qasshëm gjatë kërkesës.
    g.current_user = user

    if endpoint == "files.upload_file":
        # Kufizon trupin e kërkesës para se të lexohet; kufiri shtesë është
        # për kokat multipart. Kontrolli i saktë bëhet te FileService.
        request.max_content_length = (
            quota_service.get_usage(user)["remaining"] + 1024 * 1024
        )

    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if not csrf_token_is_valid():
            return (
                jsonify({"error": "Kërkesa nuk është e vlefshme. Rifreskoni faqen."}),
                400,
            )

    if BACKGROUND_HEADER not in request.headers:
        session["last_activity"] = time.time()

    return None


def prevent_caching(response):
    # Pas daljes, butoni "Back" nuk duhet t'i shfaqë faqet e ruajtura.
    if "current_user" in g:
        response.headers["Cache-Control"] = "no-store"

    return response


def template_context():
    return {
        "current_user": g.get("current_user"),
        "csrf_token": session.get("csrf_token", ""),
    }
