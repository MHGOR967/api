import os
import re
import secrets
import tempfile
from pathlib import Path
from typing import Any

import yt_dlp
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import HttpUrl

APP_NAME = "Social Video Downloader API"
API_KEY = os.getenv("API_KEY", "")
MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "200"))
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
QUALITY_VALUES = ("best", "2160p", "1440p", "1080p", "720p", "480p", "360p", "audio")

app = FastAPI(title=APP_NAME, version="1.1.0", description="Download authorized public media and read available metadata.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["GET"], allow_headers=["*"])


def require_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key"), authorization: str | None = Header(default=None)) -> None:
    if not API_KEY:
        raise HTTPException(status_code=503, detail="API_KEY is not configured on the server")
    bearer_key = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else ""
    if not secrets.compare_digest(x_api_key or bearer_key, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def validate_url(url: str) -> None:
    lowered = url.lower()
    if not lowered.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Only HTTP and HTTPS URLs are supported")
    if re.search(r"(localhost|127\.0\.0\.1|0\.0\.0\.0|169\.254\.|10\.|192\.168\.)", lowered):
        raise HTTPException(status_code=400, detail="Private network URLs are not allowed")


def base_ydl_options() -> dict[str, Any]:
    return {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 20, "retries": 2, "restrictfilenames": True, "max_filesize": MAX_FILE_SIZE_BYTES}


def quality_expression(quality: str) -> str:
    if quality == "audio":
        return "bestaudio/best"
    if quality == "best":
        return "bestvideo+bestaudio/best"
    height = quality.removesuffix("p")
    return f"bestvideo[height<={height}]+bestaudio/best[height<={height}]/best[height<={height}]"


def clean_formats(info: dict[str, Any]) -> list[dict[str, Any]]:
    formats = []
    seen: set[tuple[Any, Any, Any]] = set()
    for item in info.get("formats", []):
        height, ext, format_id = item.get("height"), item.get("ext"), item.get("format_id")
        if not height or not format_id:
            continue
        key = (height, ext, item.get("acodec"))
        if key in seen:
            continue
        seen.add(key)
        formats.append({"format_id": format_id, "quality": f"{height}p", "ext": ext, "filesize": item.get("filesize") or item.get("filesize_approx"), "fps": item.get("fps"), "has_audio": item.get("acodec") not in (None, "none")})
    return sorted(formats, key=lambda x: (x["quality"], x["ext"]))


def public_metadata(info: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": info.get("id"),
        "title": info.get("title"),
        "description": info.get("description"),
        "bio": info.get("description"),
        "webpage_url": info.get("webpage_url"),
        "thumbnail": info.get("thumbnail"),
        "duration_seconds": info.get("duration"),
        "uploader": info.get("uploader") or info.get("channel"),
        "uploader_id": info.get("uploader_id") or info.get("channel_id"),
        "uploader_follower_count": info.get("channel_follower_count"),
        "view_count": info.get("view_count"),
        "like_count": info.get("like_count"),
        "comment_count": info.get("comment_count"),
        "upload_date": info.get("upload_date"),
        "tags": info.get("tags") or [],
        "categories": info.get("categories") or [],
        "extractor": info.get("extractor_key"),
        "qualities": sorted({item["quality"] for item in clean_formats(info)}, key=lambda x: int(x[:-1]), reverse=True),
        "formats": clean_formats(info),
        "available": True,
    }


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {"name": APP_NAME, "status": "ok", "docs": "/docs"}


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/info", tags=["media"])
def media_info(url: HttpUrl = Query(...), _: None = Depends(require_api_key)) -> dict[str, Any]:
    validate_url(str(url))
    try:
        with yt_dlp.YoutubeDL({**base_ydl_options(), "skip_download": True}) as ydl:
            info = ydl.extract_info(str(url), download=False)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not read this URL: {exc}") from exc
    return public_metadata(info)


def remove_file(path: str) -> None:
    try:
        Path(path).unlink(missing_ok=True)
        Path(path).parent.rmdir()
    except OSError:
        pass


@app.get("/v1/download", tags=["media"])
def download_media(
    background_tasks: BackgroundTasks,
    url: HttpUrl = Query(...),
    quality: str = Query(default="best", pattern="^(best|2160p|1440p|1080p|720p|480p|360p|audio)$"),
    format: str | None = Query(default=None, pattern="^(best|audio)$"),
    _: None = Depends(require_api_key),
) -> FileResponse:
    validate_url(str(url))
    selected_quality = format or quality
    temp_dir = tempfile.mkdtemp(prefix="social-api-")
    output_template = str(Path(temp_dir) / "%(title).80s-%(id)s.%(ext)s")
    options: dict[str, Any] = {**base_ydl_options(), "outtmpl": output_template, "format": quality_expression(selected_quality), "merge_output_format": "mp4"}
    if selected_quality == "audio":
        options["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(str(url), download=True)
            downloaded = Path(ydl.prepare_filename(info))
            if selected_quality == "audio":
                downloaded = downloaded.with_suffix(".mp3")
            elif not downloaded.exists():
                candidates = list(Path(temp_dir).glob("*"))
                if candidates:
                    downloaded = candidates[0]
            if not downloaded.exists():
                raise FileNotFoundError("Downloaded file was not found")
            if downloaded.stat().st_size > MAX_FILE_SIZE_BYTES:
                raise ValueError(f"File exceeds the {MAX_FILE_SIZE_MB} MB limit")
    except Exception as exc:
        remove_file(temp_dir)
        raise HTTPException(status_code=422, detail=f"Download failed: {exc}") from exc

    filename = re.sub(r"[^A-Za-z0-9._-]", "_", downloaded.name)[:120]
    media_type = "audio/mpeg" if selected_quality == "audio" else "video/mp4"
    background_tasks.add_task(remove_file, str(downloaded))
    background_tasks.add_task(remove_file, temp_dir)
    return FileResponse(path=downloaded, media_type=media_type, filename=filename, background=background_tasks, headers={"X-API-Version": "1.1"})
