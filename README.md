# 🎤 Karaoke Toolkit (Vocal Remover & Lyrics Video Suite)

> **A focused, self‑hosted, non‑AI toolkit for vocal removal, karaoke video generation, and Spotify lyrics → SRT conversion — built on Flask and ffmpeg.**

This repository contains a **Flask-based web application** designed for developers, musicians, and karaoke creators who prefer **deterministic, auditable media processing** over opaque AI models.

The project is intentionally opinionated:
- ⚙️ Offline & self-hosted
- 🧠 Deterministic processing (no ML, no GPU)
- 🔍 Technically transparent and hackable

---

[![Python](https://img.shields.io/badge/Python-3.7+-blue.svg)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-2.0+-green.svg)](https://flask.palletsprojects.com/)
[![FFmpeg](https://img.shields.io/badge/Engine-FFmpeg-orange.svg)](https://ffmpeg.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## ✨ Features

- 🎤 **Vocal Removal (Center-Cut / Phase Cancellation)**  
  Removes most centered vocals from stereo audio using a classic phase‑inversion technique.

- 🎵 **Spotify Track → SRT Subtitles**  
  Fetches time‑synchronized lyrics from `lrclib.net` and converts them into standard SRT files.

- 🎬 **Karaoke / Lyrics Video Generator**  
  Renders MP4 videos from audio + subtitles + static or animated backgrounds using ffmpeg.

- 🖋️ **RTL Subtitle Support**  
  Persian / Arabic / English subtitles with proper shaping (Vazirmatn font by default).

- 🌐 **Minimal Web Interface**  
  Lightweight Tailwind-based UI focused on function, not marketing.

> All media processing is performed locally via ffmpeg subprocesses.


---

## 🚀 Quick Start

### Requirements

- **Python 3.7+**
- **ffmpeg** (must be available in PATH)

```bash
# macOS
brew install ffmpeg

# Ubuntu / Debian
sudo apt install ffmpeg
```

### Installation

```bash
git clone <repository-url>
cd <repository-folder>

python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate

pip install -r requirements.txt
python3 app.py
```

Open: http://localhost:5002

### 🐳 Docker (Recommended)

Docker eliminates dependency issues with ffmpeg and system fonts:

```bash
# Using docker-compose (easiest)
docker-compose up

# Or using Docker directly
docker build -t vocal-remover .
docker run -p 5002:5002 vocal-remover
```

The container includes ffmpeg and Vazirmatn font pre-installed.

---

## 📖 Usage

### 🎤 Vocal Remover

Upload a **stereo** audio file (MP3, WAV, FLAC, M4A). The application applies the following ffmpeg filter:

```
pan=stereo|c0=c0-c1|c1=c1-c0
```

**Works best with:**
- Pop / Rock / mainstream mixes
- Clearly centered lead vocals

**Limitations:**
- Not AI-based
- Mono files will not work
- Some centered instruments may be attenuated

---

### 🎵 Spotify Lyrics → SRT

1. Paste a Spotify track URL
2. Optionally specify artist name
3. Download a synchronized SRT subtitle file

Lyrics are retrieved from **lrclib.net** with multiple fallback strategies.

---

### 🎬 Karaoke Video Generator

Combine:
- 🎧 Audio track (original or instrumental)
- 📝 SRT subtitle file
- 🖼️ Image or 🎥 video background

Optional subtitle time offset is supported.

**Output:** MP4 (H.264)

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
|------|--------|-------------|
| GET | `/health` | Service health check |
| POST | `/remove-vocals` | Audio → instrumental MP3 |
| POST | `/convert` | Spotify → SRT |
| POST | `/render-video` | Media → karaoke MP4 |

**Example:**

```bash
curl -X POST http://localhost:5002/remove-vocals \
  -F "audio=@song.mp3"
```

---

## 🧠 How Vocal Removal Works

This project uses **phase cancellation (center-cut)** instead of machine learning.

### Rationale
- Fully offline and fast
- Predictable output
- No large models or external services
- Easy to inspect and modify

### Trade-offs
- Not perfect isolation
- Highly mix-dependent
- Intended for **practice, karaoke, and demos** — not studio mastering

---

## ⚠️ Limitations & Notes

- Lyrics availability depends on `lrclib.net`
- ffmpeg execution is synchronous
- Large files may require tuning timeouts for production use

This tool is primarily intended for **personal, educational, and self‑hosted workflows**.

---

## 🐛 Troubleshooting

**ffmpeg not found**
```bash
ffmpeg -version
```
Ensure ffmpeg is installed and accessible in PATH.

**Vocals still audible**  
Expected behavior for center‑cut processing.

**Distorted output**  
Ensure the source audio is stereo and reasonably well mixed.

---

## 🤝 Contributing

Issues and pull requests are welcome.

Please keep contributions focused, minimal, and well‑documented.

---

## 📝 License

MIT License

---

⭐ If this project saves you time, consider starring it.

