from flask import Flask, jsonify, render_template, session
from apscheduler.schedulers.background import BackgroundScheduler

from src.files.file_routes import file_bp, file_service
from src.admin.admin_routes import admin_bp
from src.auth.auth_routes import auth_bp
import os
from datetime import timedelta
from src.auth.auth_guard import prevent_caching, protect_routes, template_context
from src.auth.account_routes import accounts_bp
from src.auth.folder_routes import folders_bp
from src.auth.group_routes import groups_bp

app = Flask(__name__)
secret_key = os.environ.get("DFSS_SECRET_KEY")

if not secret_key:
    raise RuntimeError("Duhet ta vendosësh DFSS_SECRET_KEY para nisjes.")

app.config.update(
    SECRET_KEY=secret_key,
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

# Regjistrimi i routes per menaxhimin e fajllave
app.register_blueprint(file_bp, url_prefix="/files")

# Regjistrimi i routes per panelin administrativ
app.register_blueprint(admin_bp, url_prefix="/admin")
app.register_blueprint(auth_bp, url_prefix="/auth")
app.register_blueprint(accounts_bp, url_prefix="/accounts")
app.register_blueprint(folders_bp, url_prefix="/folders")
app.register_blueprint(groups_bp, url_prefix="/groups")
app.before_request(protect_routes)
app.after_request(prevent_caching)
app.context_processor(template_context)


@app.errorhandler(413)
def request_too_large(error):
    return jsonify({"error": "Skedari e tejkalon kuotën tuaj të lirë."}), 413


@app.route("/")
def home():
    return render_template("home.html", signed_in="user_id" in session)


if __name__ == "__main__":

    scheduler = BackgroundScheduler()

    scheduler.add_job(
        func=file_service.run_storage_maintenance,
        trigger="interval",
        seconds=10,
        id="storage_maintenance",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    scheduler.start()

    print("Monitorimi dhe rikuperimi automatik jane aktive.")

    try:
        app.run(debug=True, use_reloader=False, port=5000)
    finally:
        scheduler.shutdown()