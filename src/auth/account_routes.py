from flask import Blueprint, g, jsonify, render_template, request

from src.auth.services import user_repository
from src.files.file_routes import file_service, quota_service

# auth_guard e lejon këtë blueprint vetëm për rolin admin.
accounts_bp = Blueprint("accounts", __name__)


@accounts_bp.route("/", methods=["GET"])
def accounts_page():
    users = [
        dict(user, used_bytes=quota_service.get_usage(user)["used"])
        for user in user_repository.list_users()
    ]

    return render_template(
        "accounts/index.html",
        users=users,
        roles=sorted(user_repository.ALLOWED_ROLES),
    )


@accounts_bp.route("/<int:user_id>/<field>", methods=["POST"])
def update_account(user_id, field):
    user = user_repository.get_by_id(user_id)

    if user is None:
        return jsonify({"error": "Përdoruesi nuk u gjet."}), 404

    value = request.form.get("value", "").strip()

    try:
        if field == "role":
            user_repository.set_role(user_id, value)
            action, old = "ROLE_CHANGE", user["role"]
        elif field == "quota":
            if not (value.isascii() and value.isdigit() and len(value) <= 16):
                raise ValueError("Kuota nuk është e vlefshme.")

            user_repository.set_quota(user_id, int(value))
            action, old = "QUOTA_CHANGE", user["quota_bytes"]
        elif field == "active":
            if value not in ("0", "1"):
                raise ValueError("Gjendja nuk është e vlefshme.")

            user_repository.set_active(user_id, value == "1")
            action, old = "ACTIVE_CHANGE", user["is_active"]
        else:
            return jsonify({"error": "Veprimi nuk ekziston."}), 404
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    file_service.audit_log.record(
        g.current_user["username"],
        action,
        None,
        f"{user['username']}: {old} -> {value}",
    )

    return jsonify({"message": "Llogaria u përditësua."})
