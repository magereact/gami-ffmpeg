# Source code for the ffmpeg and ffprobe binaries shipped with Gami

Gami bundles unmodified FFmpeg 9.1 built with x264 and other libraries. The binaries are covered by the GNU GPL version 3 (see `COPYING`).
This repository provides the complete corresponding source.

- Download `gami-ffmpeg-9.1-1-source.tar` from [Releases](../../releases). It holds every upstream source archive, the build script and the
  exact configure options. No login is needed.
- SHA-256: `0a351fa34f8a0b795dc6c698d035afad1021f54bea99419d3e7763d95b71d561`
- `build.py`, `Dockerfile` and `pins.json` here are the same files as in the archive. Build steps are in `HUONG-DAN.md` (Vietnamese); in
  short, unpack the archive and run `python build.py build mac-arm64 --work <empty dir> --out <empty dir>`.

Each library keeps its own licence, included in its source archive. This project is not affiliated with FFmpeg.

---

Đây là mã nguồn đầy đủ của `ffmpeg` và `ffprobe` đi kèm Gami, theo giấy phép GNU GPL phiên bản 3. Tải file `.tar` ở mục Releases.
