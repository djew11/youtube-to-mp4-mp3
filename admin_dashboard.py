import hmac
import logging
import os
import sqlite3
from base64 import b64encode
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
DB = Path(os.environ.get("ADMIN_STATS_DB", "/tmp/converter-stats.sqlite3"))


def password():
    value = os.environ.get("ADMIN_PASSWORD", "")
    return value if len(value) >= 20 else ""


def authorized(header, secret):
    expected = b"Basic " + b64encode(f"admin:{secret}".encode())
    return hmac.compare_digest(header.encode(), expected)


def connect():
    conn = sqlite3.connect(DB, timeout=1)
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS stats (
            day TEXT NOT NULL, event TEXT NOT NULL, format TEXT NOT NULL,
            count INTEGER NOT NULL, seconds REAL NOT NULL, bytes INTEGER NOT NULL,
            PRIMARY KEY (day, event, format))""")
    except sqlite3.Error:
        conn.close()
        raise
    return conn


def record(event, fmt="", seconds=0, size=0):
    if not password():
        return
    day = datetime.now(KST).date()
    try:
        with closing(connect()) as conn, conn:
            conn.execute("""INSERT INTO stats VALUES (?, ?, ?, 1, ?, ?)
                ON CONFLICT(day, event, format) DO UPDATE SET
                count = count + 1, seconds = seconds + excluded.seconds,
                bytes = bytes + excluded.bytes""", (str(day), event, fmt, seconds, size))
            conn.execute("DELETE FROM stats WHERE day < ?", (str(day - timedelta(days=30)),))
    except sqlite3.Error as exc:
        logging.warning("Dashboard metrics unavailable: %s", exc)


def page(formats, active, ready, free_bytes, temporary_bytes):
    today = str(datetime.now(KST).date())
    with closing(connect()) as conn:
        rows = conn.execute(
            "SELECT event, format, count, seconds, bytes FROM stats WHERE day = ?", (today,)
        ).fetchall()
    metrics = {(event, fmt): (count, seconds, size) for event, fmt, count, seconds, size in rows}

    def total(event, column=0):
        return sum(value[column] for (name, _), value in metrics.items() if name == event)

    def count(event, fmt):
        return metrics.get((event, fmt), (0, 0, 0))[0]

    success = total("ready")
    completed = success + total("failed") + total("timeout")
    rate = f"{success / completed:.0%}" if completed else "—"
    average = f"{sum(total(event, 1) for event in ('ready', 'failed', 'timeout')) / completed:.1f}초" if completed else "—"
    cards = (
        ("페이지 조회", f"{total('view'):,}"),
        ("접수된 변환", f"{total('request'):,}"),
        ("성공률", rate),
        ("평균 처리 시간", average),
        ("현재 처리 중", str(active)),
        ("다운로드 대기", str(ready)),
        ("임시 파일 사용량", f"{temporary_bytes / 1024**3:.2f} GB"),
        ("서버 여유 공간", f"{free_bytes / 1024**3:.2f} GB"),
    )
    overview = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in cards)
    table = "".join(
        f"<tr><th scope=row>{fmt.upper()}</th>"
        + "".join(f"<td>{count(event, fmt):,}</td>" for event in ("request", "ready", "failed", "timeout", "download"))
        + "</tr>" for fmt in formats
    )
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>변환기 관리자</title>
<style>
:root{{font-family:system-ui,sans-serif;background:#f1f3f8;color:#192239;font-variant-numeric:tabular-nums}}
*{{box-sizing:border-box}} body{{margin:0;padding:clamp(20px,5vw,64px)}} main{{max-width:1060px;margin:auto}}
header{{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:28px}}
h1{{margin:0;font-size:clamp(25px,5vw,38px)}} h2{{font-size:20px;margin:0 0 12px}} p,dt{{color:#54647d}} p{{margin:8px 0}} a{{color:#2d4186}}
dl{{display:grid;grid-template-columns:repeat(auto-fit,minmax(144px,1fr));gap:12px;margin:0 0 28px}}
dl div,section{{background:white;border:1px solid #d8deea;border-radius:12px;padding:18px}}
dt{{font-size:13px}} dd{{margin:8px 0 0;font-size:24px;font-weight:750}}
section{{overflow:auto}} table{{border-collapse:collapse;width:100%;min-width:490px}}
th,td{{padding:12px 8px;border-bottom:1px solid #e3e8f1;text-align:right}} th:first-child{{text-align:left}}
thead th{{color:#54647d;font-size:13px}} footer{{margin-top:18px;font-size:13px}}
</style></head><body><main>
<header><div><h1>변환기 관리자</h1><p>{today} · 한국시간</p></div><a href="/admin/">새로고침</a></header>
<dl>{overview}</dl>
<section aria-labelledby="formats"><h2 id="formats">형식별 변환 현황</h2>
<table><thead><tr><th>형식</th><th>접수</th><th>완료</th><th>실패</th><th>시간 초과</th><th>다운로드</th></tr></thead>
<tbody>{table}</tbody></table></section>
<footer><p>조회 수에는 새로고침이 포함됩니다. 다운로드는 서버가 전송을 완료한 횟수입니다.</p>
<p>설정 이후 집계됩니다. 임시 저장 설정에서는 서버가 교체되면 통계가 초기화될 수 있습니다.</p></footer>
</main></body></html>""".encode()
