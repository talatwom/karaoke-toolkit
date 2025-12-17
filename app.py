import logging
import os
import re
import shutil
import subprocess
import tempfile
from datetime import timedelta
from typing import Optional, Tuple

import requests
from flask import Flask, Response, jsonify, render_template, request, send_file, after_this_request
from spotify_scraper import SpotifyClient

app = Flask(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

LRCLIB_URL = "https://lrclib.net/api/get"
LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"

spotify_link_re = re.compile(r"open\.spotify\.com/track/([A-Za-z0-9]+)")
time_re = re.compile(r"\[(\d{2}):(\d{2})(?:\.(\d{2,3}))?\]")

# Spotify client برای دریافت اطلاعات کامل ترک
spotify_client = SpotifyClient()


def parse_spotify_track_id(value: str) -> Optional[str]:
    match = spotify_link_re.search(value or "")
    return match.group(1) if match else None


def fetch_spotify_track_info(track_id: str) -> Optional[Tuple[Optional[str], Optional[str]]]:
    """
    از spotify_scraper استفاده می‌کنیم تا اطلاعات کامل ترک را بگیریم.
    برمی‌گرداند: (artist_name, track_name)
    """
    try:
        url = f"https://open.spotify.com/track/{track_id}"
        logger.info("spotify_scraper: fetching metadata for track_id=%s", track_id)
        data = spotify_client.get_track_info(url)
        if not data:
            logger.info("spotify_scraper: no data for track_id=%s", track_id)
            return None
        
        track_name = data.get("name") or data.get("title")
        artists = data.get("artists", [])
        artist_name = artists[0].get("name") if artists and len(artists) > 0 else None
        
        logger.info("spotify_scraper: found artist=%s track=%s", artist_name, track_name)
        return (artist_name, track_name)
    except Exception:
        logger.exception("spotify_scraper: exception for track_id=%s", track_id)
        return None


def lrc_time_to_delta(mm: str, ss: str, frac: Optional[str]) -> timedelta:
    ms = int(frac.ljust(3, "0")) if frac else 0
    return timedelta(minutes=int(mm), seconds=int(ss), milliseconds=ms)


def lrc_to_srt(lrc_text: str) -> str:
    rows: list[Tuple[timedelta, str]] = []
    for line in lrc_text.splitlines():
        matches = time_re.findall(line)
        lyric = time_re.sub("", line).strip()
        for mm, ss, frac in matches:
            rows.append((lrc_time_to_delta(mm, ss, frac), lyric))

    rows.sort(key=lambda x: x[0])

    def fmt(td: timedelta) -> str:
        total_ms = int(td.total_seconds() * 1000)
        hh, rem = divmod(total_ms, 3_600_000)
        mm, rem = divmod(rem, 60_000)
        ss, ms = divmod(rem, 1000)
        return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"

    srt_lines: list[str] = []
    for idx, (start, text) in enumerate(rows):
        end = rows[idx + 1][0] if idx + 1 < len(rows) else start + timedelta(seconds=3)
        srt_lines.append(str(idx + 1))
        srt_lines.append(f"{fmt(start)} --> {fmt(end)}")
        srt_lines.append(text)
        srt_lines.append("")

    return "\n".join(srt_lines)


def fetch_lrc(track: Optional[str] = None, artist: Optional[str] = None, track_id: Optional[str] = None) -> Optional[str]:
    """
    دریافت لیریک از lrclib.net
    سعی می‌کنه با track_id اول، بعد با track_name و artist_name
    """
    # اول سعی می‌کنیم با track_id (اگر داشتیم)
    if track_id:
        # روش 1: استفاده از track_id مستقیماً
        logger.info("lrclib: try get by track_id=%s", track_id)
        params = {"track_id": track_id}
        resp = requests.get(LRCLIB_URL, params=params, timeout=10)
        if resp.ok:
            data = resp.json()
            lyrics = data.get("syncedLyrics") or data.get("plainLyrics")
            if lyrics:
                logger.info("lrclib: found lyrics by track_id=%s", track_id)
                return lyrics, data.get("artistName"), data.get("trackName")
        
        # روش 2: استفاده از spotify_id
        logger.info("lrclib: try get by spotify_id=%s", track_id)
        params = {"spotify_id": track_id}
        resp = requests.get(LRCLIB_URL, params=params, timeout=10)
        if resp.ok:
            data = resp.json()
            lyrics = data.get("syncedLyrics") or data.get("plainLyrics")
            if lyrics:
                logger.info("lrclib: found lyrics by spotify_id=%s", track_id)
                return lyrics, data.get("artistName"), data.get("trackName")
        
        # روش 3: جستجو با track_id
        logger.info("lrclib: search by q=%s", track_id)
        params = {"q": track_id}
        resp = requests.get(LRCLIB_SEARCH_URL, params=params, timeout=10)
        if resp.ok:
            data = resp.json()
            if isinstance(data, list) and len(data) > 0:
                lyrics = data[0].get("syncedLyrics") or data[0].get("plainLyrics")
                if lyrics:
                    logger.info("lrclib: found lyrics via search q track_id=%s", track_id)
                    return lyrics, data[0].get("artistName"), data[0].get("trackName")
    
    # اگر با track_id پیدا نشد، با track_name و artist_name امتحان می‌کنیم
    if track:
        params = {"track_name": track}
        if artist:
            params["artist_name"] = artist
        
        logger.info("lrclib: try get by track_name=%s artist=%s", track, artist)
        resp = requests.get(LRCLIB_URL, params=params, timeout=10)
        if resp.ok:
            data = resp.json()
            lyrics = data.get("syncedLyrics") or data.get("plainLyrics")
            if lyrics:
                logger.info("lrclib: found lyrics by track/artist")
                return lyrics, data.get("artistName"), data.get("trackName")
        
        # جستجو با track_name
        search_query = f"{track} {artist}".strip() if artist else track
        logger.info("lrclib: search by q=%s", search_query)
        params = {"q": search_query}
        resp = requests.get(LRCLIB_SEARCH_URL, params=params, timeout=10)
        if resp.ok:
            data = resp.json()
            if isinstance(data, list) and len(data) > 0:
                lyrics = data[0].get("syncedLyrics") or data[0].get("plainLyrics")
                if lyrics:
                    logger.info("lrclib: found lyrics via search q=%s", search_query)
                    return lyrics, data[0].get("artistName"), data[0].get("trackName")

    return None, None, None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/remove-vocals")
def remove_vocals():
    """
    دریافت یک فایل صوتی و برگرداندن نسخهٔ بی‌کلام.
    """
    audio_file = request.files.get("audio")
    if not audio_file or audio_file.filename == "":
        return jsonify({"error": "فایل صوتی انتخاب نشده است."}), 400

    tmpdir = tempfile.mkdtemp(prefix="vocal_remove_")

    @after_this_request
    def cleanup(response):
        try:
            shutil.rmtree(tmpdir, ignore_errors=True)
        except Exception:
            logger.exception("cleanup temp dir failed: %s", tmpdir)
        return response

    input_path = os.path.join(tmpdir, "input_audio")
    audio_file.save(input_path)

    # روش ثابت: center-cut با ffmpeg
    output_path = os.path.join(tmpdir, "output_instrumental.mp3")
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        input_path,
        "-acodec",
        "libmp3lame",
        "-af",
        "pan=stereo|c0=c0-c1|c1=c1-c0",
        output_path,
    ]

    logger.info("remove_vocals ffmpeg command: %s", " ".join(cmd))
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        logger.exception("ffmpeg not found")
        return jsonify({"error": "ffmpeg روی سیستم نصب نیست یا در PATH پیدا نشد."}), 500

    if proc.returncode != 0 or not os.path.exists(output_path):
        logger.error("remove_vocals ffmpeg failed: %s", proc.stderr)
        return jsonify({"error": "خطا در پردازش فایل صوتی.", "detail": proc.stderr[-2000:]}), 500

    return send_file(
        output_path,
        mimetype="audio/mpeg",
        as_attachment=True,
        download_name="instrumental.mp3",
    )


@app.post("/render-video")
def render_video():
    """
    دریافت ویدیو یا عکس + (اختیاری) موزیک + فایل SRT و خروجی ویدیو با لیریک رندر شده با فونت وزیر.
    """
    mode = request.form.get("mode", "video")  # video | image

    video_file = request.files.get("video")
    image_file = request.files.get("image")
    srt_file = request.files.get("srt")
    audio_file = request.files.get("audio")
    audio_source = request.form.get("audio_source", "original")  # original | external

    if not srt_file or srt_file.filename == "":
        return jsonify({"error": "فایل SRT انتخاب نشده است."}), 400

    if mode == "image":
        # در حالت عکس، حتماً باید عکس و فایل موزیک داشته باشیم
        if not image_file or image_file.filename == "":
            return jsonify({"error": "در حالت ساخت ویدیو از روی عکس، انتخاب عکس الزامی است."}), 400
        if not audio_file or audio_file.filename == "":
            return jsonify({"error": "برای ساخت ویدیو از روی عکس، فایل موزیک هم لازم است."}), 400
    else:
        # حالت پیش‌فرض: ویدیو
        if not video_file or video_file.filename == "":
            return jsonify({"error": "فایل ویدیو انتخاب نشده است."}), 400
        if audio_source == "external" and (not audio_file or audio_file.filename == ""):
            return jsonify({"error": "برای استفاده از موزیک خارجی، فایل موزیک را هم انتخاب کنید."}), 400

    tmpdir = tempfile.mkdtemp(prefix="lyrics_video_")

    @after_this_request
    def cleanup(response):
        try:
            shutil.rmtree(tmpdir, ignore_errors=True)
        except Exception:
            logger.exception("cleanup temp dir failed: %s", tmpdir)
        return response

    srt_path = os.path.join(tmpdir, "subtitles.srt")
    output_path = os.path.join(tmpdir, "output.mp4")
    srt_file.save(srt_path)

    # اگر کاربر آفست زمانی برای لیریک داده باشد (ثانیه؛ مثبت=دیرتر، منفی=زودتر)
    offset_str = request.form.get("subtitle_offset")
    if offset_str:
        try:
            offset_sec = float(offset_str)
        except ValueError:
            offset_sec = 0.0
        if offset_sec != 0.0:
            # SRT را درجا شیفت می‌دهیم
            try:
                with open(srt_path, "r", encoding="utf-8") as f:
                    srt_text = f.read()
            except UnicodeDecodeError:
                with open(srt_path, "r", encoding="latin-1") as f:
                    srt_text = f.read()

            def shift_timecode(tc: str, delta_ms: int) -> str:
                # tc: 'HH:MM:SS,mmm'
                hh, mm, rest = tc.split(":")
                ss, ms = rest.split(",")
                total_ms = (
                    int(hh) * 3600000
                    + int(mm) * 60000
                    + int(ss) * 1000
                    + int(ms)
                    + delta_ms
                )
                if total_ms < 0:
                    total_ms = 0
                hh2, rem = divmod(total_ms, 3600000)
                mm2, rem = divmod(rem, 60000)
                ss2, ms2 = divmod(rem, 1000)
                return f"{hh2:02d}:{mm2:02d}:{ss2:02d},{ms2:03d}"

            import re as _re

            delta_ms = int(offset_sec * 1000)

            def repl(match: "_re.Match[str]") -> str:
                start = match.group(1)
                end = match.group(2)
                return f"{shift_timecode(start, delta_ms)} --> {shift_timecode(end, delta_ms)}"

            srt_text = _re.sub(
                r"(\d{2}:\d{2}:\d{2},\d{3})\s-->\s(\d{2}:\d{2}:\d{2},\d{3})",
                repl,
                srt_text,
            )

            with open(srt_path, "w", encoding="utf-8") as f:
                f.write(srt_text)

    # فیلتر ساب‌تایتل با فونت وزیر (Vazirmatn باید روی سیستم نصب باشد)
    # استایل پیش‌فرض مناسب برای ویدیوهای ~1080p (کارائوکه):
    # FontName=Vazirmatn, FontSize=48, Bold=1, Outline=3, Shadow=1
    subtitles_filter = (
        f"subtitles={srt_path}:"
        "force_style='FontName=Vazirmatn,FontSize=48,Bold=1,Outline=3,Shadow=1'"
    )

    cmd: list[str] = ["ffmpeg", "-y"]

    if mode == "image":
        # از عکس + موزیک، ویدیو با لیریک بساز
        image_path = os.path.join(tmpdir, "input_image")
        audio_path = os.path.join(tmpdir, "input_audio")
        image_file.save(image_path)
        audio_file.save(audio_path)

        cmd.extend(
            [
                "-loop",
                "1",
                "-i",
                image_path,
                "-i",
                audio_path,
                "-vf",
                subtitles_filter,
                "-map",
                "0:v",
                "-map",
                "1:a",
                "-c:v",
                "libx264",
                "-tune",
                "stillimage",
                "-c:a",
                "aac",
                "-shortest",
                output_path,
            ]
        )
    else:
        # از ویدیو (با صدای اصلی یا موزیک خارجی) ویدیو با لیریک بساز
        video_path = os.path.join(tmpdir, "input_video")
        video_file.save(video_path)

        cmd.extend(
            [
                "-i",
                video_path,
            ]
        )

        # اگر کاربر موزیک خارجی انتخاب کرده
        if audio_source == "external" and audio_file:
            audio_path = os.path.join(tmpdir, "input_audio")
            audio_file.save(audio_path)
            cmd.extend(["-i", audio_path])

        cmd.extend(
            [
                "-vf",
                subtitles_filter,
            ]
        )

        # map ویدیو و صدا
        if audio_source == "external" and audio_file:
            # ویدیو از ورودی 0، صدا از ورودی 1
            cmd.extend(["-map", "0:v", "-map", "1:a"])
        else:
            # استفاده از صدای اصلی ویدیو
            cmd.extend(["-map", "0:v", "-map", "0:a?"])

        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                "-shortest",
                output_path,
            ]
        )

    logger.info("ffmpeg command: %s", " ".join(cmd))
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        logger.exception("ffmpeg not found")
        return jsonify({"error": "ffmpeg روی سیستم نصب نیست یا در PATH پیدا نشد."}), 500

    if proc.returncode != 0 or not os.path.exists(output_path):
        logger.error("ffmpeg failed: %s", proc.stderr)
        return jsonify({"error": "خطا در پردازش ویدیو.", "detail": proc.stderr[-2000:]}), 500

    return send_file(
        output_path,
        mimetype="video/mp4",
        as_attachment=True,
        download_name="lyrics_video.mp4",
    )


@app.post("/convert")
def convert():
    body = request.get_json(force=True, silent=True) or {}
    track = body.get("track") or body.get("track_name")
    artist = body.get("artist") or body.get("artist_name")

    if not track:
        return jsonify({"error": "track is required"}), 400

    track_id = parse_spotify_track_id(track)
    logger.info("convert: input track=%s artist=%s track_id=%s", track, artist, track_id)
    track_name = None if track_id else track

    # سعی اول: با track_id/track_name/artist
    lrc, found_artist, found_track = fetch_lrc(track=track_name, artist=artist, track_id=track_id)

    # اگر پیدا نشد و track_id داریم، از spotify_scraper اطلاعات کامل را می‌گیریم
    if not lrc and track_id:
        logger.info("convert: fallback spotify_scraper for track_id=%s", track_id)
        spotify_info = fetch_spotify_track_info(track_id)
        if spotify_info:
            artist_guess, track_guess = spotify_info
            logger.info("convert: spotify_scraper found artist=%s track=%s", artist_guess, track_guess)
            # با اطلاعات کامل دوباره جستجو کن
            lrc, found_artist, found_track = fetch_lrc(
                track=track_guess or track_name,
                artist=artist_guess or artist,
                track_id=track_id,
            )
            # اگر هنوز پیدا نشد ولی اطلاعات spotify داریم، از آنها برای نام فایل استفاده می‌کنیم
            if not found_artist and artist_guess:
                found_artist = artist_guess
            if not found_track and track_guess:
                found_track = track_guess

    if not lrc:
        logger.info("convert: lyrics not found for track=%s track_id=%s", track, track_id)
        return jsonify({"error": "lyrics not found"}), 404

    srt = lrc_to_srt(lrc)

    # نام فایل را از نام ترک/آرتیست حدس می‌زنیم؛ اگر نبود از track_id
    def safe_name(val: str) -> str:
        cleaned = re.sub(r"[\\/:*?\"<>|]+", "_", val).strip()
        return cleaned or "lyrics"

    base_name = (
        (found_track or "").strip()
        or (track_name or "").strip()
        or (track or "").strip()
        or (track_id or "").strip()
        or "lyrics"
    )
    artist_part = (found_artist or artist or "").strip()
    if artist_part and base_name:
        base_name = f"{artist_part} - {base_name}"

    filename = f"{safe_name(base_name)}.srt"
    logger.info("convert: success filename=%s", filename)
    return Response(
        srt,
        mimetype="text/srt",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_PORT", "5002"))
    debug = os.getenv("FLASK_DEBUG", "True").lower() == "true"
    app.run(host=host, port=port, debug=debug)

