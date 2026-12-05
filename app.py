#!/usr/bin/env python3
"""Local website: upload a heritage 3D drawing, 변환, download a practical-tool derivative."""
from __future__ import annotations

import argparse
import threading
import uuid
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from heritage_convert.convert import convert_drawing
from heritage_convert.jobs import execute_convert_job, execute_revise_job, read_status, result_payload, write_status
from heritage_convert.makerworld import run_makerworld_upload
from heritage_convert.revise import revise_job

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DEFAULT_DATA = ROOT / "data" / "jobs"
ALLOWED = {".3mf", ".stl", ".obj"}
MAX_BYTES = 80 * 1024 * 1024


def create_app(data_dir: Path | None = None) -> Flask:
    data_root = Path(data_dir) if data_dir is not None else DEFAULT_DATA
    data_root.mkdir(parents=True, exist_ok=True)
    app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")
    app.config["DATA_DIR"] = data_root
    app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.errorhandler(413)
    def too_large(_exc):
        return jsonify({"error": "파일이 너무 큽니다. 80MB 이하 .3mf/.stl만 올려 주세요."}), 413

    @app.errorhandler(HTTPException)
    def http_error(exc: HTTPException):
        if request.path.startswith("/api/"):
            return jsonify({"error": exc.description or exc.name}), exc.code
        return exc

    @app.errorhandler(Exception)
    def unhandled(exc: Exception):
        if isinstance(exc, HTTPException):
            return http_error(exc)
        if request.path.startswith("/api/"):
            return jsonify({"error": f"변환 중 오류: {exc}"}), 500
        raise exc

    @app.post("/api/convert")
    def api_convert():
        uploaded = request.files.get("file")
        if uploaded is None or not uploaded.filename:
            return jsonify({"error": "도면 파일이 없습니다."}), 400
        suffix = Path(uploaded.filename).suffix.lower()
        if suffix not in ALLOWED:
            return jsonify({"error": "허용 형식: .3mf, .stl, .obj"}), 400
        job_id = uuid.uuid4().hex
        job_dir = data_root / job_id
        upload_dir = job_dir / "upload"
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_name = Path(uploaded.filename).name
        upload_path = upload_dir / safe_name
        uploaded.save(upload_path)
        try:
            result = convert_drawing(upload_path, job_dir)
        except Exception as exc:
            return jsonify({"error": f"변환 중 오류: {exc}"}), 500
        return jsonify(result_payload(job_id, result, job_dir))

    @app.post("/api/convert/start")
    def api_convert_start():
        uploaded = request.files.get("file")
        if uploaded is None or not uploaded.filename:
            return jsonify({"error": "도면 파일이 없습니다."}), 400
        suffix = Path(uploaded.filename).suffix.lower()
        if suffix not in ALLOWED:
            return jsonify({"error": "허용 형식: .3mf, .stl, .obj"}), 400
        job_id = uuid.uuid4().hex
        job_dir = data_root / job_id
        upload_dir = job_dir / "upload"
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_name = Path(uploaded.filename).name
        upload_path = upload_dir / safe_name
        write_status(
            job_dir,
            percent=3,
            message="파일을 서버에 올리는 중",
            stage="upload",
            job_id=job_id,
        )
        uploaded.save(upload_path)
        write_status(
            job_dir,
            percent=6,
            message="업로드 완료. 변환을 시작합니다",
            stage="queued",
            job_id=job_id,
        )

        def worker():
            try:
                execute_convert_job(upload_path, job_dir, with_grok=True, job_id=job_id)
            except Exception:
                return

        threading.Thread(target=worker, daemon=True).start()
        return jsonify({"job_id": job_id, "status_url": f"/api/jobs/{job_id}/status"})

    @app.get("/api/jobs/<job_id>/status")
    def api_status(job_id: str):
        job_dir = data_root / job_id
        if not job_dir.is_dir():
            return jsonify({"error": "작업을 찾을 수 없습니다.", "done": False, "percent": 0}), 404
        try:
            return jsonify(read_status(job_dir))
        except Exception:
            return jsonify(
                {
                    "percent": 0,
                    "message": "진행 상태를 다시 읽는 중",
                    "stage": "queued",
                    "done": False,
                    "error": None,
                    "result": None,
                    "job_id": job_id,
                }
            )

    @app.post("/api/jobs/<job_id>/revise/start")
    def api_revise_start(job_id: str):
        job_dir = data_root / job_id
        if not job_dir.is_dir():
            return jsonify({"error": "변환 작업을 찾을 수 없습니다. 먼저 변환을 하세요."}), 404
        payload = request.get_json(silent=True) or {}
        message = str(payload.get("message") or "").strip()
        if not message:
            return jsonify({"error": "수정할 내용을 적어 주세요."}), 400
        write_status(job_dir, percent=4, message="수정 요청을 받았습니다", stage="revise", job_id=job_id)

        def worker():
            try:
                execute_revise_job(job_dir, message, job_id=job_id, with_grok=True)
            except Exception:
                return

        threading.Thread(target=worker, daemon=True).start()
        return jsonify({"job_id": job_id, "status_url": f"/api/jobs/{job_id}/status"})

    @app.post("/api/jobs/<job_id>/revise")
    def api_revise(job_id: str):
        job_dir = data_root / job_id
        if not job_dir.is_dir():
            return jsonify({"error": "변환 작업을 찾을 수 없습니다. 먼저 변환을 하세요."}), 404
        payload = request.get_json(silent=True) or {}
        message = str(payload.get("message") or "").strip()
        if not message:
            return jsonify({"error": "수정할 내용을 적어 주세요."}), 400
        try:
            revised = revise_job(job_dir, message)
        except Exception as exc:
            return jsonify({"error": f"수정 중 오류: {exc}"}), 500
        return jsonify(
            {
                "reply": revised.reply,
                "refused": revised.refused,
                "params": revised.params,
                "history": revised.history,
                "original_sha256": revised.original_sha256,
                "converted_download": f"/jobs/{job_id}/converted",
                "original_download": f"/jobs/{job_id}/original",
            }
        )

    def _send_job_file(path: Path):
        save = request.args.get("save") == "1"
        return send_from_directory(
            path.parent,
            path.name,
            as_attachment=save,
            download_name=path.name if save else None,
        )

    @app.post("/api/jobs/<job_id>/makerworld")
    def api_makerworld(job_id: str):
        job_dir = data_root / job_id
        converted = job_dir / "converted" / "practical_tool.3mf"
        if not converted.is_file():
            return jsonify({"error": "변환된 도면이 없습니다. 먼저 변환하세요."}), 404
        payload = request.get_json(silent=True) or {}
        form = request.form
        title = str(payload.get("title") or form.get("title") or "").strip()
        description = str(payload.get("description") or form.get("description") or "").strip()
        upload_type = str(payload.get("upload_type") or form.get("upload_type") or "remix").strip().lower()
        token = str(payload.get("token") or form.get("token") or "").strip() or None
        use_chrome = str(payload.get("use_chrome") or form.get("use_chrome") or "1") not in {"0", "false", "False"}
        if not title or not description:
            return jsonify({"error": "MakerWorld 제목과 설명을 적어 주세요."}), 400
        photo_dir = job_dir / "makerworld_photos"
        photos: list[Path] = []
        for uploaded in request.files.getlist("photos"):
            if not uploaded.filename:
                continue
            photo_dir.mkdir(parents=True, exist_ok=True)
            dest = photo_dir / Path(uploaded.filename).name
            uploaded.save(dest)
            photos.append(dest)
        try:
            package, result = run_makerworld_upload(
                converted,
                job_dir / "makerworld_package",
                title=title,
                description=description,
                upload_type=upload_type,
                token=token,
                photos=photos or None,
                use_chrome=use_chrome,
            )
        except Exception as exc:
            return jsonify({"error": f"MakerWorld 업로드 오류: {exc}"}), 500
        return jsonify(
            {
                "ok": result.ok,
                "status": result.status,
                "http_status": result.http_status,
                "listing_url": result.listing_url,
                "design_id": result.design_id,
                "endpoint": result.endpoint,
                "package_dir": str(package.package_dir),
                "drawing_sha256": package.drawing_sha256,
                "photos": [p.name for p in package.photo_paths],
                "body_head": (result.body or "")[:800],
            }
        )

    @app.get("/jobs/<job_id>/converted")
    def download_converted(job_id: str):
        converted = data_root / job_id / "converted" / "practical_tool.3mf"
        if not converted.is_file():
            abort(404)
        return _send_job_file(converted)

    @app.get("/jobs/<job_id>/original")
    def download_original(job_id: str):
        orig_dir = data_root / job_id / "original"
        if not orig_dir.is_dir():
            abort(404)
        files = [p for p in orig_dir.iterdir() if p.is_file()]
        if not files:
            abort(404)
        return _send_job_file(files[0])

    return app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18787)
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA))
    args = parser.parse_args()
    app = create_app(Path(args.data_dir))
    app.run(host=args.host, port=args.port, debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    main()
