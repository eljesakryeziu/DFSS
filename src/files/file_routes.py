
from flask import (
    Blueprint,
    request,
    jsonify,
    send_file,
    render_template
)

from src.files.file_service import FileService


file_bp = Blueprint("files", __name__)

file_service = FileService()


# Hapja e faqes kryesore
@file_bp.route("/", methods=["GET"])
def files_page():
    filename = request.args.get("filename")
    owner = request.args.get("owner")
    file_type = request.args.get("file_type")

    results = file_service.search_files(
        filename=filename,
        owner=owner,
        file_type=file_type
    )

    deleted_files = file_service.get_deleted_files()

    return render_template(
        "files/index.html",
        files=results,
        deleted_files=deleted_files
    )


# Ngarkimi i fajllit
@file_bp.route("/upload", methods=["POST"])
def upload_file():
    if "file" not in request.files:
        return jsonify({"error": "Nuk u dergua asnje fajll"}), 400

    uploaded_file = request.files["file"]

    if uploaded_file.filename == "":
        return jsonify({"error": "Zgjedh nje fajll"}), 400

    owner = request.form.get("owner", "user1")

    metadata = file_service.upload_file(uploaded_file, owner)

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
    file_path = file_service.download_file(file_id)

    if file_path is None:
        return jsonify({"error": "Fajlli nuk u gjet"}), 404

    return send_file(
        file_path,
        as_attachment=True,
        download_name=file_service.files[file_id].filename
    )


# Fshirja e fajllit ne shporte
@file_bp.route("/delete/<file_id>", methods=["DELETE"])
def delete_file(file_id):
    success = file_service.delete_file(file_id)

    if not success:
        return jsonify({"error": "Fajlli nuk u gjet"}), 404

    return jsonify({
        "message": "Fajlli u dergua ne shporte"
    })


# Rikthimi i fajllit
@file_bp.route("/restore/<file_id>", methods=["POST"])
def restore_file(file_id):
    success = file_service.restore_file(file_id)

    if not success:
        return jsonify({
            "error": "Fajlli nuk mund te rikthehet"
        }), 400

    return jsonify({
        "message": "Fajlli u rikthye me sukses"
    })
