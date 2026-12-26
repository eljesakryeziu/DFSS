from flask import Blueprint, g, jsonify, render_template, request

from src.auth.access_service import DENIED_MESSAGE, MANAGE, OWNER, WRITE
from src.auth.services import (
    folder_repository,
    get_access,
    group_repository,
    user_repository,
)
from src.files.file_routes import file_service

folders_bp = Blueprint("folders", __name__)


def audit(action, folder, description=""):
    file_service.audit_log.record(
        g.current_user["username"],
        action,
        folder["folder_id"],
        f"Dosja: {folder['name']}" + (f" - {description}" if description else ""),
    )


def find_folder(folder_id, required_level):
    """Kthen (dosja, None) ose (None, përgjigja e refuzimit)."""
    access = get_access(g.current_user)
    level = access.folder_level(folder_id)

    if level >= required_level:
        return access.folders[folder_id], None

    if folder_id not in access.folders:
        return None, (jsonify({"error": "Dosja nuk u gjet."}), 404)

    audit(
        "ACCESS_DENIED",
        access.folders[folder_id],
        f"{request.method} {request.path}",
    )

    return None, (jsonify({"error": DENIED_MESSAGE}), 403)


@folders_bp.route("/", methods=["GET"])
def folders_page():
    folders = get_access(g.current_user).visible_folders()

    for folder in folders:
        if folder["level"] >= MANAGE:
            folder["grants"] = folder_repository.list_grants(folder["folder_id"])

    return render_template(
        "folders/index.html",
        folders=folders,
        groups=group_repository.list_groups(),
    )


@folders_bp.route("/", methods=["POST"])
def create_folder():
    parent_id = request.form.get("parent_id") or None
    owner_id = g.current_user["user_id"]

    if parent_id:
        parent, denied = find_folder(parent_id, WRITE)

        if denied:
            return denied

        # E gjithë pema ka një pronar, që trashëgimia të jetë e qartë.
        owner_id = parent["owner_id"]

    name = request.form.get("name", "")

    try:
        folder_id = folder_repository.create_folder(name, owner_id, parent_id)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    audit("FOLDER_CREATE", {"folder_id": folder_id, "name": name.strip()})

    return jsonify({"message": "Dosja u krijua.", "folder_id": folder_id}), 201


@folders_bp.route("/<folder_id>", methods=["DELETE"])
def delete_folder(folder_id):
    folder, denied = find_folder(folder_id, OWNER)

    if denied:
        return denied

    if file_service.folder_has_files(folder_id):
        return (
            jsonify({"error": "Dosja ka skedarë, ndoshta në kosh. Nuk u fshi."}),
            409,
        )

    try:
        folder_repository.delete_folder(folder_id)
    except ValueError as error:
        return jsonify({"error": str(error)}), 409

    audit("FOLDER_DELETE", folder)

    return jsonify({"message": "Dosja u fshi."})


@folders_bp.route("/<folder_id>/unit", methods=["POST"])
def set_unit(folder_id):
    folder, denied = find_folder(folder_id, OWNER)

    if denied:
        return denied

    name = request.form.get("unit", "").strip()
    group = group_repository.get_by_name(name) if name else None

    if name and group is None:
        return jsonify({"error": "Grupi nuk u gjet."}), 404

    folder_repository.set_unit(folder_id, group["group_id"] if group else None)
    audit("PERMISSION_GRANT", folder, f"njësia: {name or 'asnjë'}")

    return jsonify({"message": "Njësia e dosjes u ruajt."})


@folders_bp.route("/<folder_id>/permissions", methods=["POST"])
def grant_permission(folder_id):
    folder, denied = find_folder(folder_id, MANAGE)

    if denied:
        return denied

    subject_type = request.form.get("subject_type", "")
    subject_name = request.form.get("subject_name", "").strip()
    permission = request.form.get("permission", "")

    if subject_type == "user":
        subject = user_repository.get_by_username(subject_name)

        if subject is None or subject["is_active"] != 1:
            return jsonify({"error": "Përdoruesi nuk u gjet."}), 404

        if subject["user_id"] == folder["owner_id"]:
            return jsonify({"error": "Pronari i ka tashmë të gjitha lejet."}), 400

        subject_id = subject["user_id"]
    elif subject_type == "group":
        subject = group_repository.get_by_name(subject_name)

        if subject is None:
            return jsonify({"error": "Grupi nuk u gjet."}), 404

        subject_id = subject["group_id"]
    else:
        return jsonify({"error": "Zgjidhni përdorues ose grup."}), 400

    try:
        folder_repository.grant(folder_id, subject_type, subject_id, permission)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    audit("PERMISSION_GRANT", folder, f"{subject_type} {subject_name}: {permission}")

    return jsonify({"message": "Leja u dha."})


@folders_bp.route(
    "/<folder_id>/permissions/<subject_type>/<int:subject_id>", methods=["DELETE"]
)
def revoke_permission(folder_id, subject_type, subject_id):
    folder, denied = find_folder(folder_id, MANAGE)

    if denied:
        return denied

    if not folder_repository.revoke(folder_id, subject_type, subject_id):
        return jsonify({"error": "Leja nuk u gjet."}), 404

    audit("PERMISSION_REVOKE", folder, f"{subject_type} #{subject_id}")

    return jsonify({"message": "Leja u hoq."})
