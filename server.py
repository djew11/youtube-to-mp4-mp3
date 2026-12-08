import html
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import admin_dashboard
from locales import LANGUAGES, localized_page, preferred_language, public_origin, sitemap

PUBLIC = Path(__file__).resolve().parent / "public"
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")
VIDEO_FORMATS = {"mp4": "video/mp4", "webm": "video/webm", "mkv": "video/x-matroska"}
AUDIO_FORMATS = {
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "wav": "audio/wav",
    "flac": "audio/flac",
    "opus": "audio/ogg",
}
FORMATS = {**VIDEO_FORMATS, **AUDIO_FORMATS}
AUDIO_CODECS = {
    "mp3": "libmp3lame", "m4a": "aac", "wav": "pcm_s16le", "flac": "flac", "opus": "libopus",
}
LOSSLESS_FORMATS = {"wav", "flac"}
VIDEO_QUALITIES = (2160, 1440, 1080, 720, 480, 360)
AUDIO_QUALITIES = (320, 256, 192, 128, 96)
SLOTS = threading.BoundedSemaphore(2)
MAX_BYTES = 10 * 1024**3
MAX_SECONDS = 4 * 60 * 60
CONVERT_TIMEOUT = 30 * 60
RESULT_TTL = 15 * 60
JOBS = {}
JOBS_LOCK = threading.Lock()
MAX_JOBS = 4


def expire_job(token):
    with JOBS_LOCK:
        job = JOBS.pop(token, None)
    if job:
        job["directory"].cleanup()



def youtube_id(value):
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        url = urlsplit(value.strip())
    except ValueError:
        return None
    if url.scheme not in {"https", "http"} or url.username or url.password:
        return None
    parts = url.path.strip("/").split("/")
    if url.netloc == "youtu.be" and len(parts) == 1:
        candidate = parts[0]
    elif url.netloc in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        if url.path == "/watch":
            candidate = parse_qs(url.query).get("v", [""])[0]
        elif len(parts) == 2 and parts[0] in {"shorts", "live"}:
            candidate = parts[1]
        else:
            return None
    else:
        return None
    return candidate if VIDEO_ID.fullmatch(candidate) else None


class Handler(BaseHTTPRequestHandler):
    def response(self, status, data, content_type, cache="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        if urlsplit(self.path).path in {"/admin", "/admin/"}:
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def error(self, status, message):
        self.response(status, json.dumps({"error": message}, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_HEAD(self):
        if urlsplit(self.path).path.startswith("/api/jobs/"):
            self.error(405, "Method not allowed")
            return
        self.do_GET()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in {"/admin", "/admin/"}:
            self.show_dashboard()
            return
        match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})(/download)?", path)
        if match:
            self.get_job(*match.groups())
            return
        if path == "/api/status":
            ready = bool(shutil.which("yt-dlp") and shutil.which("ffmpeg"))
            self.response(200, json.dumps({"ready": ready}).encode(), "application/json")
            return
        if path == "/":
            locale = preferred_language(self.headers.get("Accept-Language", ""))
            self.send_response(302)
            self.send_header("Location", f"/{locale}/")
            self.send_header("Vary", "Accept-Language")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path == "/robots.txt":
            origin = public_origin()
            body = f"User-agent: *\nAllow: /\nSitemap: {origin}/sitemap.xml\n" if origin else "User-agent: *\nDisallow: /\n"
            self.response(200, body.encode(), "text/plain; charset=utf-8")
            return
        if path == "/sitemap.xml" and public_origin():
            self.response(200, sitemap(public_origin()).encode(), "application/xml; charset=utf-8")
            return
        locale = path.strip("/")
        assets = {
            **{f"/{key}/": ("index.html", "text/html") for key in LANGUAGES},
            "/app.js": ("app.js", "text/javascript"),
            "/style.css": ("style.css", "text/css"),
            "/ads.txt": ("ads.txt", "text/plain"),
        }
        if path not in assets:
            self.error(404, "페이지를 찾을 수 없습니다.")
            return
        name, content_type = assets[path]
        if name == "ads.txt":
            entry = os.getenv("ADS_TXT_ENTRY", "")
            if not entry:
                self.error(404, "광고 판매자 항목이 아직 설정되지 않았습니다.")
                return
            data = (entry + "\n").encode()
        else:
            data = (PUBLIC / name).read_bytes()
        if name == "index.html":
            client = os.getenv("ADSENSE_CLIENT", "")
            slot = os.getenv("ADSENSE_SLOT", "")
            if re.fullmatch(r"ca-pub-\d+", client) and re.fullmatch(r"\d+", slot):
                ad = (
                    f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={html.escape(client)}" crossorigin="anonymous"></script>'
                    f'<ins class="adsbygoogle" style="display:block" data-ad-client="{client}" data-ad-slot="{slot}" data-ad-format="auto" data-full-width-responsive="true"></ins>'
                    '<script>(window.adsbygoogle=window.adsbygoogle||[]).push({});</script>'
                )
            else:
                ad = '<div class="ad-placeholder" aria-hidden="true"></div>'
            data = localized_page(data.decode(), locale, ad).encode()
            if self.command == "GET":
                admin_dashboard.record("view")
        self.response(200, data, content_type + "; charset=utf-8", "public, max-age=300" if name in {"app.js", "style.css"} else "no-store")

    def show_dashboard(self):
        secret = admin_dashboard.password()
        if not secret:
            self.error(404, "페이지를 찾을 수 없습니다.")
            return
        if not admin_dashboard.authorized(self.headers.get("Authorization", ""), secret):
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Converter Admin", charset="UTF-8"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        with JOBS_LOCK:
            active = sum(job["status"] == "running" for job in JOBS.values())
            ready = sum(job["status"] == "ready" for job in JOBS.values())
            directories = [Path(job["directory"].name) for job in JOBS.values()]
        used = 0
        for directory in directories:
            try:
                files = list(directory.iterdir())
            except FileNotFoundError:
                continue
            for file in files:
                try:
                    used += file.stat().st_size
                except FileNotFoundError:
                    continue
        free = shutil.disk_usage(tempfile.gettempdir()).free
        try:
            data = admin_dashboard.page(FORMATS, active, ready, free, used)
        except sqlite3.Error:
            self.error(503, "통계를 읽을 수 없습니다.")
            return
        self.response(200, data, "text/html; charset=utf-8")

    def do_POST(self):
        if self.path != "/api/convert":
            self.error(404, "요청을 찾을 수 없습니다.")
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError
            request = json.loads(self.rfile.read(size))
            if not isinstance(request, dict):
                raise ValueError
        except (ValueError, UnicodeError):
            self.error(400, "요청 형식이 올바르지 않습니다.")
            return

        key = youtube_id(request.get("url"))
        fmt = request.get("format")
        if not key or not isinstance(fmt, str) or fmt not in FORMATS or request.get("authorized") is not True:
            self.error(400, "유튜브 링크, 저장 형식, 다운로드 권한을 확인해주세요.")
            return
        is_video = fmt in VIDEO_FORMATS
        quality = request.get("quality", 1080 if is_video else 192)
        allowed = VIDEO_QUALITIES if is_video else AUDIO_QUALITIES
        if fmt in LOSSLESS_FORMATS:
            quality_label = ""
        elif type(quality) is int and quality in allowed:
            quality_label = f"-{quality}{'p' if is_video else 'k'}"
        else:
            self.error(400, "지원하는 해상도 또는 비트레이트를 선택해주세요.")
            return
        downloader = shutil.which("yt-dlp")
        ffmpeg = shutil.which("ffmpeg")
        if not downloader or not ffmpeg:
            self.error(503, "변환 서버에 yt-dlp와 FFmpeg가 필요합니다.")
            return
        with JOBS_LOCK:
            if len(JOBS) >= MAX_JOBS or not SLOTS.acquire(blocking=False):
                self.error(429, "변환 작업이 진행 중입니다. 잠시 뒤 다시 시도해주세요.")
                return
            try:
                directory = tempfile.TemporaryDirectory(prefix="clip-convert-")
            except OSError:
                SLOTS.release()
                self.error(503, "변환 작업 공간을 만들 수 없습니다.")
                return
            token = uuid.uuid4().hex
            job = {"status": "running", "directory": directory, "format": fmt,
                   "filename": f"clip-{key}{quality_label}.{fmt}"}
            JOBS[token] = job
        admin_dashboard.record("request", fmt)
        threading.Thread(target=self.run_job, args=(token, job, downloader, ffmpeg, key, fmt, quality),
                         daemon=True).start()
        self.send_json(202, {"status": "running", "job": token})

    def send_json(self, status, payload):
        self.response(status, json.dumps(payload).encode(), "application/json")

    def run_job(self, token, job, downloader, ffmpeg, key, fmt, quality):
        started = time.monotonic()
        result = {"status": "failed"}
        try:
            output = self.convert(downloader, ffmpeg, key, fmt, quality, job["directory"].name)
            result = {"status": "ready", "path": output, "size": output.stat().st_size}
        except subprocess.TimeoutExpired:
            result = {"status": "timeout"}
        except subprocess.CalledProcessError as error:
            detail = (error.stderr or b"").decode("utf-8", errors="replace").strip()[-1500:]
            if "confirm you’re not a bot" in detail or "confirm you're not a bot" in detail:
                result["reason"] = "youtube_access_restricted"
            print(f"Conversion {token} ({fmt}) failed in {Path(error.cmd[0]).name}: {detail!r}", flush=True)
        except (OSError, ValueError) as error:
            print(f"Conversion {token} ({fmt}) failed: {str(error)!r}", flush=True)
        finally:
            admin_dashboard.record(result["status"], fmt, time.monotonic() - started, result.get("size", 0))
            if result["status"] != "ready":
                job["directory"].cleanup()
            with JOBS_LOCK:
                job.update(result)
            SLOTS.release()
            timer = threading.Timer(RESULT_TTL, expire_job, args=(token,))
            timer.daemon = True
            timer.start()

    def convert(self, downloader, ffmpeg, key, fmt, quality, temp):
        options = [
            "--ignore-config", "--no-playlist", "--no-progress", "--no-warnings",
            "--socket-timeout", "12", "--retries", "1", "--fragment-retries", "1",
            "--ffmpeg-location", ffmpeg, "--max-filesize", str(MAX_BYTES),
            "--match-filter", f"duration <= {MAX_SECONDS} & !is_live",
        ]
        if shutil.which("node"):
            options += ["--js-runtimes", "node"]
        audio = fmt in AUDIO_FORMATS
        if audio:
            options += ["-f", "bestaudio/best", "-o", str(Path(temp) / "source.%(ext)s")]
        else:
            caps = (f"[height<={quality}]", f"[width<={quality}]")
            video_filter, audio_filter = {
                "mp4": ("[ext=mp4]", "[ext=m4a]"),
                "webm": ("[ext=webm]", "[ext=webm]"),
                "mkv": ("", ""),
            }[fmt]
            videos = [f"bv{video_filter}{cap}+ba{audio_filter}" for cap in caps]
            combined = [f"b{video_filter}{cap}" for cap in caps]
            options += [
                "-o", str(Path(temp) / "video.%(ext)s"), "-f", "/".join(videos + combined),
                "-S", f"res:{quality}", "--merge-output-format", fmt, "--remux-video", fmt,
            ]
        deadline = time.monotonic() + CONVERT_TIMEOUT
        subprocess.run(
            [downloader, *options, "--", f"https://www.youtube.com/watch?v={key}"],
            cwd=temp, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            timeout=CONVERT_TIMEOUT, check=True,
        )
        output = Path(temp) / f"video.{fmt}"
        if audio:
            sources = [path for path in Path(temp).glob("source.*") if path.is_file()]
            if len(sources) != 1:
                raise ValueError("Expected one downloaded audio source")
            command = [ffmpeg, "-nostdin", "-i", str(sources[0]), "-map", "0:a:0",
                       "-c:a", AUDIO_CODECS[fmt]]
            if fmt not in LOSSLESS_FORMATS:
                command += ["-b:a", f"{quality}k"]
            command += ["-fs", str(MAX_BYTES + 1), str(output)]
            subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           timeout=max(0, deadline - time.monotonic()), check=True)
            sources[0].unlink()
        if not output.is_file() or not 0 < output.stat().st_size <= MAX_BYTES:
            raise ValueError("Invalid output file")
        return output

    def get_job(self, token, download):
        stream = None
        with JOBS_LOCK:
            job = JOBS.get(token)
            if job:
                payload = {"status": job["status"]}
                if "reason" in job:
                    payload["reason"] = job["reason"]
                if job["status"] == "ready":
                    payload.update(size=job["size"], filename=job["filename"],
                                   download=f"/api/jobs/{token}/download")
                    if download:
                        stream = job["path"].open("rb")
        if not job:
            self.send_json(404, {"status": "expired"})
        elif not download:
            self.send_json(200, payload)
        elif stream is None:
            self.send_json(409, payload)
        else:
            with stream:
                self.send_response(200)
                self.send_header("Content-Type", FORMATS[job["format"]])
                self.send_header("Content-Disposition", f'attachment; filename="{job["filename"]}"')
                self.send_header("Content-Length", str(job["size"]))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                try:
                    shutil.copyfileobj(stream, self.wfile)
                except (BrokenPipeError, ConnectionResetError):
                    pass
                else:
                    admin_dashboard.record("download", job["format"], size=job["size"])


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8080"))
    with ThreadingHTTPServer((host, port), Handler) as server:
        print(f"Clip Converter listening on http://{host}:{port}", flush=True)
        server.serve_forever()
