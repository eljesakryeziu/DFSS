from flask import Blueprint, g, jsonify, render_template, request

from src.auth.access_service import DENIED_MESSAGE
from src.auth.services import group_repository, user_repository
from src.files.file_routes import file_service

groups_bp = Blueprint("groups", __name__)


def audit(action, description):
    file_service.audit_log.record(
        g.current_user["username"], action, None, description
    )


def can_manage(group):
    """Admini menaxhon çdo grup; leader vetëm grupet që i ka krijuar."""
    user = g.current_user

    return user["role"] == "admin" or (
        user["role"] == "leader" and group["leader_id"] == user["user_id"]
    )


def find_managed_group(group_id):
    group = group_repository.get_by_id(group_id)

    if group is None:
        return None, (jsonify({"error": "Grupi nuk u gjet."}), 404)

    if not can_manage(group):
        audit("ACCESS_DENIED", f"{request.method} {request.path}")
        return None, (jsonify({"error": DENIED_MESSAGE}), 403)

    return group, None


@groups_bp.route("/", methods=["GET"])
def groups_page():
    user = g.current_user
    groups = [
        dict(group, can_manage=can_manage(group))
        for group in group_repository.list_groups()
        if can_manage(group)
        or any(m["user_id"] == user["user_id"] for m in group["members"])
    ]

    return render_template(
        "groups/index.html",
        groups=groups,
        can_create=user["role"] in ("admin", "leader"),
    )


@groups_bp.route("/", methods=["POST"])
def create_group():
    if g.current_user["role"] not in ("admin", "leader"):
        audit("ACCESS_DENIED", f"{request.method} {request.path}")
        return jsonify({"error": DENIED_MESSAGE}), 403

    name = request.form.get("name", "")

    try:
        group_id = group_repository.create_group(name, g.current_user["user_id"])
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    audit("GROUP_CREATE", f"Grupi: {name.strip()}")

    return jsonify({"message": "Grupi u krijua.", "group_id": group_id}), 201


@groups_bp.route("/<int:group_id>", methods=["DELETE"])
def delete_group(group_id):
    group, denied = find_managed_group(group_id)

    if denied:
        return denied

    group_repository.delete_group(group_id)
    audit("GROUP_DELETE", f"Grupi: {group['name']}")

    return jsonify({"message": "Grupi dhe lejet e tij u hoqën."})


@groups_bp.route("/<int:group_id>/members", methods=["POST"])
def add_member(group_id):
    group, denied = find_managed_group(group_id)

    if denied:
        return denied

    user = user_repository.get_by_username(request.form.get("username", ""))

    if user is None or user["is_active"] != 1:
        return jsonify({"error": "Përdoruesi nuk u gjet."}), 404

    group_repository.add_member(group_id, user["user_id"])
    audit("GROUP_MEMBER_ADD", f"Grupi: {group['name']} - {user['username']}")

    return jsonify({"message": "Anëtari u shtua."})


@groups_bp.route("/<int:group_id>/members/<int:user_id>", methods=["DELETE"])
def remove_member(group_id, user_id):
    group, denied = find_managed_group(group_id)

    if denied:
        return denied

    if not group_repository.remove_member(group_id, user_id):
        return jsonify({"error": "Anëtari nuk u gjet."}), 404

    user = user_repository.get_by_id(user_id)
    audit("GROUP_MEMBER_REMOVE", f"Grupi: {group['name']} - {user['username']}")

    return jsonify({"message": "Anëtari u hoq."})
