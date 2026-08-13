import os
import re
import secrets
import tempfile
from pathlib import Path
from typing import Any

import yt_dlp
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, HttpUrl

APP_NAME = "Social Video Downloader API"
API_KEY = os.getenv("API_KEY", "")
MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "200"))
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

app = FastAPI(
    title=APP_NAME,
    version="1.0.0",
    description="API for downloading publicly accessible media that the caller is authorized to download.",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


class DownloadRequest(BaseModel):
    url: HttpUrl = Field(..., description="Public media URL")
    format: str = Field(default="best", pattern="^(best|audio)$")


def require_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    authorization: str | None = Header(default=None),
) -> None:
    """Require an API key in X-API-Key or Authorization: Bearer <key>."""
    if not API_KEY:
        raise HTTPException(status_code=503, detail="API_KEY is not configured on the server")
    bearer_key = ""
    if authorization and authorization.lower().startswith("bearer "):
        bearer_key = authorization[7:].strip()
    if not secrets.compare_digest(x_api_key or bearer_key, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def validate_url(url: str) -> None:
    lowered = url.lower()
    if not lowered.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Only HTTP and HTTPS URLs are supported")
    if re.search(r"(localhost|127\.0\.0\.1|0\.0\.0\.0|169\.254\.|10\.|192\.168\.)", lowered):
        raise HTTPException(status_code=400, detail="Private network URLs are not allowed")


def ydl_options() -> dict[str, Any]:
    return {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "retries": 2,
        "nocheckcertificate": False,
        "restrictfilenames": True,
        "max_filesize": MAX_FILE_SIZE_BYTES,
    }


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {"name": APP_NAME, "status": "ok", "docs": "/docs"}


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/info", tags=["media"])
def media_info(url: HttpUrl = Query(...), _: None = Depends(require_api_key)) -> dict[str, Any]:
    """Return title, duration, thumbnail, and available metadata without downloading the file."""
    validate_url(str(url))
    options = {**ydl_options(), "skip_download": True}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(str(url), download=False)
            info = ydl.sanitize_info(info)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not read this URL: {exc}") from exc

    return {
        "id": info.get("id"),
        "title": info.get("title"),
        "webpage_url": info.get("webpage_url"),
        "duration_seconds": info.get("duration"),
        "thumbnail": info.get("thumbnail"),
        "uploader": info.get("uploader"),
        "extractor": info.get("extractor_key"),
        "available": True,
    }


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
    format: str = Query(default="best", pattern="^(best|audio)$"),
    _: None = Depends(require_api_key),
) -> FileResponse:
    """Download one publicly accessible video or audio file as an HTTP response."""
    validate_url(str(url))
    temp_dir = tempfile.mkdtemp(prefix="social-api-")
    output_template = str(Path(temp_dir) / "%(title).80s-%(id)s.%(ext)s")
    options = {
        **ydl_options(),
        "outtmpl": output_template,
        "format": "bestaudio/best" if format == "audio" else "best[ext=mp4]/best",
        "postprocessors": ([{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}] if format == "audio" else []),
    }

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(str(url), download=True)
            downloaded = Path(ydl.prepare_filename(info))
            if format == "audio":
                downloaded = downloaded.with_suffix(".mp3")
            if not downloaded.exists():
                matches = list(Path(temp_dir).glob("*"))
                if not matches:
                    raise FileNotFoundError("Downloaded file was not found")
                downloaded = matches[0]
            if downloaded.stat().st_size > MAX_FILE_SIZE_BYTES:
                raise ValueError(f"File exceeds the {MAX_FILE_SIZE_MB} MB limit")
    except Exception as exc:
        remove_file(temp_dir)
        raise HTTPException(status_code=422, detail=f"Download failed: {exc}") from exc

    media_type = "audio/mpeg" if format == "audio" else "video/mp4"
    filename = re.sub(r"[^A-Za-z0-9._-]", "_", downloaded.name)[:120]
    background_tasks.add_task(remove_file, str(downloaded))
    background_tasks.add_task(remove_file, temp_dir)
    return FileResponse(
        path=downloaded,
        media_type=media_type,
        filename=filename,
        background=background_tasks,
        headers={"X-API-Version": "1"},
    )
