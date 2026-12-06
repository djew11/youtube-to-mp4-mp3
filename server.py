import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from locales import LANGUAGES, localized_page, preferred_language, public_origin, sitemap

PUBLIC = Path(__file__).resolve().parent / "public"
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")
FORMATS = {"mp4": "video/mp4", "mp3": "audio/mpeg"}
VIDEO_QUALITIES = (2160, 1440, 1080, 720, 480, 360)
AUDIO_QUALITIES = (320, 256, 192, 128, 96)
DEFAULT_QUALITY = {"mp4": 1080, "mp3": 192}
SLOTS = threading.BoundedSemaphore(2)
MAX_BYTES = 120 * 1024 * 1024
MAX_SECONDS = 600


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
        self.end_headers()
        self.wfile.write(data)

    def error(self, status, message):
        self.response(status, json.dumps({"error": message}, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self):
        path = urlsplit(self.path).path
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
        self.response(200, data, content_type + "; charset=utf-8", "public, max-age=300" if name in {"app.js", "style.css"} else "no-store")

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
        quality = request.get("quality", DEFAULT_QUALITY[fmt])
        allowed = VIDEO_QUALITIES if fmt == "mp4" else AUDIO_QUALITIES
        if type(quality) is not int or quality not in allowed:
            self.error(400, "지원하는 해상도 또는 비트레이트를 선택해주세요.")
            return
        downloader = shutil.which("yt-dlp")
        ffmpeg = shutil.which("ffmpeg")
        if not downloader or not ffmpeg:
            self.error(503, "변환 서버에 yt-dlp와 FFmpeg가 필요합니다.")
            return
        if not SLOTS.acquire(blocking=False):
            self.error(429, "변환 작업이 진행 중입니다. 잠시 뒤 다시 시도해주세요.")
            return
        try:
            self.convert(downloader, ffmpeg, key, fmt, quality)
        finally:
            SLOTS.release()

    def convert(self, downloader, ffmpeg, key, fmt, quality):
        with tempfile.TemporaryDirectory(prefix="clip-convert-") as temp:
            options = [
                "--ignore-config", "--no-playlist", "--no-progress", "--no-warnings",
                "--socket-timeout", "12", "--retries", "1", "--fragment-retries", "1",
                "--ffmpeg-location", ffmpeg, "--max-filesize", str(MAX_BYTES),
                "--match-filter", f"duration <= {MAX_SECONDS} & !is_live",
                "-o", str(Path(temp) / "video.%(ext)s"),
            ]
            if shutil.which("node"):
                options += ["--js-runtimes", "node"]
            if fmt == "mp3":
                options += ["-f", "bestaudio/best", "-x", "--audio-format", "mp3", "--audio-quality", f"{quality}K"]
            else:
                # Accept streams that fit the selected cap on either edge.
                caps = (f"[height<={quality}]", f"[width<={quality}]")
                videos = [f"bv[ext=mp4]{cap}+ba[ext=m4a]" for cap in caps]
                combined = [f"b[ext=mp4]{cap}" for cap in caps]
                options += [
                    "-f", "/".join(videos + combined),
                    "-S", f"res:{quality}", "--merge-output-format", "mp4",
                ]
            try:
                process = subprocess.run(
                    [downloader, *options, "--", f"https://www.youtube.com/watch?v={key}"],
                    cwd=temp, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=150,
                )
            except subprocess.TimeoutExpired:
                self.error(504, "변환 시간이 초과됐습니다. 더 짧은 영상으로 다시 시도해주세요.")
                return
            output = Path(temp) / f"video.{fmt}"
            if process.returncode or not output.is_file() or not 0 < output.stat().st_size <= MAX_BYTES:
                self.error(422, "변환 가능한 파일을 받지 못했습니다. 영상 공개 여부와 길이, 파일 형식을 확인해주세요.")
                return
            self.send_response(200)
            self.send_header("Content-Type", FORMATS[fmt])
            unit = "p" if fmt == "mp4" else "k"
            self.send_header("Content-Disposition", f'attachment; filename="clip-{key}-{quality}{unit}.{fmt}"')
            self.send_header("Content-Length", str(output.stat().st_size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            try:
                with output.open("rb") as stream:
                    shutil.copyfileobj(stream, self.wfile)
            except (BrokenPipeError, ConnectionResetError):
                pass


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8080"))
    with ThreadingHTTPServer((host, port), Handler) as server:
        print(f"Clip Converter listening on http://{host}:{port}", flush=True)
        server.serve_forever()
