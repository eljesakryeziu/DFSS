
import os

from flask import (
    Blueprint,
    g,
    request,
    jsonify,
    send_file,
    render_template
)

from src.auth.access_service import DENIED_MESSAGE, READ, WRITE
from src.auth.quota_service import QuotaExceeded, QuotaService
from src.auth.services import auth_database, get_access
from src.storage.distributed_service import DistributedFileService

file_bp = Blueprint("files", __name__)

file_service = DistributedFileService()

quota_service = QuotaService(
    auth_database,
    file_service.repository.get_owner_bytes
)

file_service.quota_service = quota_service


# Regjistron tentimin pa leje dhe kthen pergjigjen e refuzimit (FR-02)
def refuse(object_id):
    file_service.audit_log.record(
        g.current_user["username"],
        "ACCESS_DENIED",
        object_id,
        request.method + " " + request.path
    )

    return jsonify({"error": DENIED_MESSAGE}), 403


# Kthen None kur lejohet, perndryshe pergjigjen e refuzimit
def deny_file_access(file_id, required_level):
    metadata = file_service.files.get(file_id)

    # Fajllin qe nuk ekziston e trajton FileService (404)
    if metadata is None:
        return None

    if get_access(g.current_user).file_level(metadata) >= required_level:
        return None

    return refuse(file_id)


# Hapja e faqes kryesore
@file_bp.route("/", methods=["GET"])
def files_page():
    filename = request.args.get("filename")
    owner = request.args.get("owner")
    file_type = request.args.get("file_type")
    folder_id = request.args.get("folder")

    access = get_access(g.current_user)

    if folder_id and access.folder_level(folder_id) < READ:
        exists = folder_id in access.folders

        if exists:
            refuse(folder_id)

        return render_template(
            "auth/refused.html",
            message=DENIED_MESSAGE if exists else "Dosja nuk u gjet"
        ), 403 if exists else 404

    results = [
        file
        for file in file_service.search_files(
            filename=filename,
            owner=owner,
            file_type=file_type
        )
        if access.file_level(file) >= READ
        and (not folder_id or file.folder_id == folder_id)
    ]

    deleted_files = [
        file
        for file in file_service.get_deleted_files()
        if access.file_level(file) >= WRITE
    ]

    return render_template(
        "files/index.html",
        trash=request.args.get("view") == "trash",
        files=results,
        deleted_files=deleted_files,
        writable_ids={
            file.file_id
            for file in results
            if access.file_level(file) >= WRITE
        },
        folders=access.visible_folders(),
        folder_path=access.folder_path,
        usage=quota_service.get_usage(g.current_user)
    )


# Ngarkimi i fajllit
@file_bp.route("/upload", methods=["POST"])
def upload_file():
    if "file" not in request.files:
        return jsonify({"error": "Nuk u dergua asnje fajll"}), 400

    uploaded_file = request.files["file"]

    if uploaded_file.filename == "":
        return jsonify({"error": "Zgjedh nje fajll"}), 400

    folder_id = request.form.get("folder_id") or None

    if folder_id:
        access = get_access(g.current_user)

        if folder_id not in access.folders:
            return jsonify({"error": "Dosja nuk u gjet"}), 404

        if access.folder_level(folder_id) < WRITE:
            return refuse(folder_id)

    # Pronari eshte gjithmone perdoruesi i identifikuar
    owner = g.current_user["username"]

    level = request.form.get("level", "standard").lower()

    if level not in ("standard", "kritik"):
        return jsonify({"error": "Nivel i pavlefshem"}), 400

    try:
        metadata = file_service.upload_file(
            uploaded_file, owner, folder_id, level=level
        )

   
    except QuotaExceeded as error:
        file_service.audit_log.record(owner, "UPLOAD_FAILED", None, str(error))

        return jsonify({"error": str(error)}), 413

    return jsonify({
        "message": "Fajlli u ngarkua me sukses",
        "file_id": metadata.file_id,
        "filename": metadata.filename,
        "file_size": metadata.file_size,
        "owner": metadata.owner
    }), 201


# Shkarkimi i fajllit
@file_bp.route("/download/<file_id>", methods=["GET"])
def download_file(file_id):
    denied = deny_file_access(file_id, READ)

    if denied:
        return denied

    try:
        file_path = file_service.download_file(
            file_id,
            actor=g.current_user["username"]
        )

    except OSError:
        return jsonify({
            "error": "Skedari perkohesisht i paarritshem"
        }), 503

    if file_path is None:
        return jsonify({
            "error": "Fajlli nuk u gjet"
        }), 404

    if isinstance(file_path, (str, os.PathLike)):
        file_path = os.path.abspath(file_path)

    return send_file(
        file_path,
        as_attachment=True,
        download_name=file_service.files[file_id].filename
    )


# Fshirja e fajllit ne shporte
@file_bp.route("/delete/<file_id>", methods=["DELETE"])
def delete_file(file_id):
    denied = deny_file_access(file_id, WRITE)

    if denied:
        return denied

    success = file_service.delete_file(
        file_id,
        actor=g.current_user["username"]
    )

    if not success:
        return jsonify({"error": "Fajlli nuk u gjet"}), 404

    return jsonify({
        "message": "Fajlli u dergua ne shporte"
    })


# Rikthimi i fajllit
@file_bp.route("/restore/<file_id>", methods=["POST"])
def restore_file(file_id):
    denied = deny_file_access(file_id, WRITE)

    if denied:
        return denied

    success = file_service.restore_file(
        file_id,
        actor=g.current_user["username"]
    )

    if not success:
        return jsonify({
            "error": "Fajlli nuk mund te rikthehet"
        }), 400

    return jsonify({
        "message": "Fajlli u rikthye me sukses"
    })
