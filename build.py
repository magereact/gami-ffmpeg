"""Tự dựng ffmpeg và ffprobe gọn cho Gami từ mã nguồn đã ghim: có phần GPL (x264), không bao giờ có phần "nonfree".

    python packaging/ffmpeg/build.py fetch                    # tải mã nguồn (kiểm sha256) vào build/ffmpeg/src
    python packaging/ffmpeg/build.py build mac-arm64          # dựng ra build/ffmpeg/mac-arm64
    python packaging/ffmpeg/build.py pin mac-arm64            # ghi sha256 của bản vừa dựng vào pins.json
    python packaging/ffmpeg/build.py source                   # gói mã nguồn phải giao kèm: build/ffmpeg/*-source.tar

mac-arm64 và mac-x64 dựng trên máy Mac có Xcode; linux-x64 và win-x64 dựng chéo trong Docker (xem README.md cùng thư mục).
Chỉ dùng thư viện chuẩn của Python 3.10 trở lên. Mọi công cụ dựng ngoài trình biên dịch cũng dựng từ mã nguồn đã ghim.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = HERE / "pins.json"
TEXTS = HERE.parent / "licenses/ffmpeg"         # giấy phép của từng thư viện, licenses.py chép cả vào gói
OUT = HERE.parent.parent / "build/ffmpeg"
VERSION = "9.1"
REVISION = 1            # tăng khi đổi thư viện, thành phần hoặc cách dựng mà ffmpeg vẫn cùng phiên bản
X264 = "b35605ace3ddf7c1a5d67a2eb553f034aef41d55"       # x264 không ra bản đánh số; đây là đầu nhánh stable ngày 27/12/2026

# tên: (địa chỉ gốc, sha256, giấy phép, file giấy phép). Chữ ký đã kiểm bản nào: README.md
SOURCES = {
    "ffmpeg": (f"https://ffmpeg.org/releases/ffmpeg-{VERSION}.tar.xz",
               "1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433", "GPL-3.0-or-later", ("LICENSE.md", "COPYING.GPLv3")),
    "x264": (f"https://code.videolan.org/videolan/x264/-/archive/{X264}/x264-{X264}.tar.gz",
             "cd71a7515b0e9a012e1ac9b1f8415bebcaf6fc97d4db32286642ac4c0fbe24f9", "GPL-2.0-or-later", ("COPYING", "AUTHORS")),
    "dav1d": ("https://download.videolan.org/pub/videolan/dav1d/1.6.0/dav1d-1.6.0.tar.xz",
              "bf6e056c1260cd0de03bacc41a49c738809750c7c3544ec2629070dc512562b7", "BSD-2-Clause", ("COPYING",)),
    "libass": ("https://github.com/libass/libass/releases/download/0.17.5/libass-0.17.5.tar.xz",
               "2dca25c0e0c837ddf00b52011b3f82cac1e4ddd3ad018227806b0c2288864acc", "ISC", ("COPYING",)),
    "freetype": ("https://download.savannah.gnu.org/releases/freetype/freetype-2.15.0.tar.xz",
                 "93cd47eb719c325107f2d3cf087d06299e944c3b48a40b55537302304dea1dd5", "FTL", ("LICENSE.TXT", "docs/FTL.TXT")),
    "fribidi": ("https://github.com/fribidi/fribidi/releases/download/v1.0.18/fribidi-1.0.18.tar.xz",
                "1de5e8073d035388b71d0b2d452b1da1f8caeea8a7702997b401fe1b6250727f", "LGPL-2.1-or-later", ("COPYING",)),
    "harfbuzz": ("https://github.com/harfbuzz/harfbuzz/releases/download/15.2.0/harfbuzz-15.2.0.tar.xz",
                 "e2ec49090744383cdbe7df808c1cedaafba06a97be8dc4211fe546ba585f12cb", "MIT-Modern-Variant", ("COPYING",)),
    "zlib": ("https://zlib.net/zlib-1.4.tar.xz",
             "4f11c512053d7bab8d9e9b89bde3575add3e4c50a383b42ef6cb837035fc5a7c", "Zlib", ("LICENSE",)),
    "expat": ("https://github.com/libexpat/libexpat/releases/download/R_2_11_0/expat-2.11.0.tar.xz",
              "61e7614b602201c28a189dafee78f5bceaee192bbde46a930752ff09cf5542fa", "MIT", ("COPYING",)),
    "fontconfig": ("https://gitlab.freedesktop.org/api/v4/projects/890/packages/generic/fontconfig/2.18.4/fontconfig-2.18.4.tar.xz",
                   "95013637eff5f81d4871dd16cd098c273264c16d0f9f0b27cc43b81b2794bee3", "MIT", ("COPYING",)),
    "openssl": ("https://github.com/openssl/openssl/releases/download/openssl-3.5.10/openssl-3.5.10.tar.gz",
                "809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03", "Apache-2.0", ("LICENSE.txt",)),
    # công cụ dựng, không nằm trong file chạy
    "pkgconf": ("https://distfiles.ariadne.space/pkgconf/pkgconf-3.0.11.tar.xz",
                "d0cd841bc8e55b9da888106c00dc256d05b7d1d8e5a46f4be4eb4c5125bd2dc4", "", ()),
    "meson": ("https://github.com/mesonbuild/meson/releases/download/1.13.1/meson-1.13.1.tar.gz",
              "5d9174368bcbd90902a8283311ac28f8d8a4aca7e0a01a8da4d547917add3cf2", "", ()),
    "ninja": ("https://github.com/ninja-build/ninja/archive/refs/tags/v1.13.2.tar.gz",
              "974d6b2f4eeefa25625d34da3cb36bdcebe7fbce40f4c16ac0835fd1c0cbae17", "", ()),
    "nasm": ("https://www.nasm.us/pub/nasm/releasebuilds/3.02/nasm-3.02.tar.xz",
             "87336eba53b4acfe917424ab5d500d2b0054d9f5148d35c2273ccf2cfb712f0d", "", ()),
}

# ---------------------------------------------------------------- thành phần của ffmpeg
# Giải mã để rộng: người dùng đưa vào clip điện thoại, máy quay, video tải về. Phần ghi ra và bộ lọc chỉ lấy thứ Gami dùng và vài thứ
# gần đó. Cố ý không có hls, dash, sdp: tên file .mp4 mà ruột là danh sách phát thì ffmpeg không được đi mở địa chỉ hay file khác.
DECODERS = """
    h264 hevc libdav1d vp8 vp9 mpeg4 mpeg1video mpeg2video h263 h263i h263p msmpeg4v1 msmpeg4v2 msmpeg4v3 wmv1 wmv2 wmv3 vc1 flv theora
    svq1 svq3 cinepak mjpeg mjpegb prores prores_raw apv dnxhd cfhd dvvideo qtrle rpza smc ffv1 huffyuv ffvhuff utvideo rawvideo v210
    png apng gif webp webp_anim bmp tiff wrapped_avframe
    aac aac_latm mp1float mp2float mp3float opus vorbis flac alac ac3 eac3 dca truehd amrnb amrwb wmav1 wmav2 wmapro wavpack
    adpcm_ima_qt adpcm_ima_wav adpcm_ms qdm2 qdmc mace3 mace6 pcm_alaw pcm_mulaw pcm_u8 pcm_s8 pcm_s16le pcm_s16be pcm_s24le pcm_s24be
    pcm_s32le pcm_s32be pcm_f32le pcm_f32be pcm_f64le pcm_f64be pcm_bluray pcm_dvd movtext""".split()
DEMUXERS = """
    mov matroska avi mpegts mpegps mpegvideo flv asf ogg dv m4v h264 hevc obu ivf rawvideo mjpeg gif apng webp_anim
    image2 image2pipe image_png_pipe image_jpeg_pipe image_webp_pipe image_gif_pipe image_bmp_pipe image_tiff_pipe
    aac ac3 eac3 mp3 flac wav w64 aiff caf amr pcm_s16le concat ffmetadata""".split()
ENCODERS = "libx264 aac mjpeg png rawvideo wrapped_avframe pcm_s16le pcm_s24le".split()
MUXERS = """mp4 mov ipod matroska webm mpegts adts wav pcm_s16le image2 image2pipe mjpeg rawvideo null ffmetadata
    framemd5 framecrc md5""".split()
FILTERS = """
    scale crop pad setsar setdar split overlay boxblur gblur eq colorchannelmixer fps tpad trim setpts settb format null copy
    transpose hflip vflip rotate select metadata blackdetect ass fade xfade concat hstack vstack drawbox tonemap
    color gradients testsrc testsrc2 smptebars mandelbrot nullsrc
    aresample aformat apad atrim asetpts asplit anull acopy volume volumedetect amix loudnorm afade acrossfade atempo aselect
    silencedetect ebur128 sine anullsrc""".split()
# drive.py đọc thẳng video Google Drive qua https nên phải có mạng; file, fd, pipe là đọc ghi trên máy
PROTOCOLS = "file fd pipe http https httpproxy tcp tls".split()

MAC_MIN = "12.0"
TARGETS = {     # libs: thứ tự dựng
    "mac-arm64": {"host": "aarch64-apple-darwin", "cpu": "aarch64", "os": "darwin", "cc": "clang -arch arm64",
                  "libs": ["freetype", "fribidi", "harfbuzz", "libass", "x264", "dav1d"]},
    "mac-x64": {"host": "x86_64-apple-darwin", "cpu": "x86_64", "os": "darwin", "cc": "clang -arch x86_64",
                "libs": ["freetype", "fribidi", "harfbuzz", "libass", "x264", "dav1d"]},
    "linux-x64": {"host": "x86_64-linux-gnu", "cpu": "x86_64", "os": "linux", "cc": "x86_64-linux-gnu-gcc",
                  "libs": ["zlib", "expat", "openssl", "freetype", "fontconfig", "fribidi", "harfbuzz", "libass", "x264", "dav1d"]},
    "win-x64": {"host": "x86_64-w64-mingw32", "cpu": "x86_64", "os": "windows", "cc": "x86_64-w64-mingw32-gcc",
                "libs": ["zlib", "freetype", "fribidi", "harfbuzz", "libass", "x264", "dav1d"]},
}


def sha256(f: Path) -> str:
    with f.open("rb") as r:
        return hashlib.file_digest(r, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(r.read()).hexdigest()


def tarball(name: str) -> str:
    base = SOURCES[name][0].rsplit("/", 1)[1]
    return base if base.startswith(name) else f"{name}-{base}"


def fetch(src: Path) -> None:
    src.mkdir(parents=True, exist_ok=True)
    for name, (url, want, *_) in SOURCES.items():
        dest = src / tarball(name)
        if not dest.is_file():
            print("Tải", url, flush=True)
            part = dest.with_name(dest.name + ".part")
            with urllib.request.urlopen(url, timeout=120) as r, part.open("wb") as f:
                shutil.copyfileobj(r, f)
            part.replace(dest)
        if (got := sha256(dest)) != want:
            raise SystemExit(f"{dest}: sai mã kiểm tra ({got}), xoá file rồi tải lại")


class Build:
    def __init__(self, target: str, src: Path, work: Path, out: Path, jobs: int):
        self.name, self.t, self.src, self.out, self.jobs = target, TARGETS[target], src, out, jobs
        self.work, self.tools, self.prefix = work, work / "tools", work / "prefix"
        self.mac, self.win = self.t["os"] == "darwin", self.t["os"] == "windows"
        self.cross = "" if self.mac else self.t["host"] + "-"
        flags = f"-O2 -ffunction-sections -fdata-sections -ffile-prefix-map={work}=."
        if not self.mac:
            flags += " -fPIC" if not self.win else ""
        self.cflags = flags
        self.native = {**os.environ, "PATH": f"{self.tools / 'bin'}{os.pathsep}{os.environ['PATH']}", "LC_ALL": "C", "TZ": "UTC",
                       "SOURCE_DATE_EPOCH": "1764547200", "ZERO_AR_DATE": "1"}
        for k in ("CFLAGS", "CXXFLAGS", "LDFLAGS", "CPPFLAGS", "PKG_CONFIG_PATH", "CC", "CXX"):
            self.native.pop(k, None)
        self.env = {**self.native, "CC": self.t["cc"], "CXX": self.t["cc"].replace("clang", "clang++").replace("gcc", "g++"),
                    "CFLAGS": flags, "CXXFLAGS": flags, "PKG_CONFIG": str(self.tools / "bin/pkgconf"),
                    "PKG_CONFIG_LIBDIR": str(self.prefix / "lib/pkgconfig")}
        if self.mac:
            self.env["MACOSX_DEPLOYMENT_TARGET"] = MAC_MIN
        else:
            self.env.update({k: self.cross + v for k, v in (("AR", "ar"), ("RANLIB", "ranlib"), ("STRIP", "strip"), ("NM", "nm"))})

    def run(self, cmd: list, cwd: Path, env: dict | None = None) -> None:
        print("+", cwd.name, " ".join(map(str, cmd))[:300], flush=True)
        with (self.work / "build.log").open("ab") as log:
            log.write(f"\n### {cwd}: {cmd}\n".encode())
            log.flush()
            r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env or self.env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        if r.returncode:
            tail = (self.work / "build.log").read_text(errors="replace").splitlines()[-40:]
            raise SystemExit("\n".join(tail) + f"\nLỗi ở {cwd.name}, xem {self.work / 'build.log'}")

    def make(self, cwd: Path, *targets: str, env: dict | None = None) -> None:
        self.run(["make", f"-j{self.jobs}", *targets], cwd, env)

    def unpack(self, name: str) -> Path:
        dest = self.work / "src" / name
        dest.mkdir(parents=True)
        self.run(["tar", "xf", self.src / tarball(name), "-C", dest, "--strip-components", "1"], self.work, self.native)
        return dest

    # ---------------- công cụ dựng, chạy trên máy đang dựng
    def build_tools(self) -> None:
        (self.tools / "bin").mkdir(parents=True)
        d = self.unpack("pkgconf")
        self.run(["./configure", f"--prefix={self.tools}", "--disable-shared", "--enable-static"], d, self.native)
        self.make(d, "install", env=self.native)
        if self.t["cpu"] == "x86_64":
            d = self.unpack("nasm")
            self.run(["./configure", f"--prefix={self.tools}"], d, self.native)
            self.make(d, "nasm", env=self.native)
            shutil.copy(d / "nasm", self.tools / "bin/nasm")
        d = self.unpack("ninja")
        self.run([sys.executable, "configure.py", "--bootstrap"], d, self.native)
        shutil.copy(d / "ninja", self.tools / "bin/ninja")
        self.unpack("meson")
        cc, cxx = self.env["CC"].split(), self.env["CXX"].split()
        (self.work / "cross.ini").write_text(
            f"[binaries]\nc = {cc}\ncpp = {cxx}\nobjc = {cc}\nobjcpp = {cxx}\nar = '{self.cross}ar'\nstrip = '{self.cross}strip'\n"
            f"pkg-config = '{self.tools / 'bin/pkgconf'}'\n" + (f"windres = '{self.cross}windres'\n" if self.win else "")
            + ("nasm = '" + str(self.tools / "bin/nasm") + "'\n" if self.t["cpu"] == "x86_64" else "")
            + f"[properties]\nneeds_exe_wrapper = true\npkg_config_libdir = '{self.prefix / 'lib/pkgconfig'}'\n"
            f"[host_machine]\nsystem = '{self.t['os']}'\ncpu_family = '{self.t['cpu']}'\ncpu = '{self.t['cpu']}'\nendian = 'little'\n",
            encoding="utf-8")

    # ---------------- thư viện
    def autotools(self, name: str, *args: str) -> None:
        d = self.unpack(name)
        self.run(["./configure", f"--prefix={self.prefix}", f"--host={self.t['host']}", "--disable-shared", "--enable-static", *args], d)
        self.make(d)
        self.make(d, "install")

    def meson(self, name: str, *args: str) -> None:
        d = self.unpack(name)
        env = {k: v for k, v in self.env.items() if k not in ("CC", "CXX", "CFLAGS", "CXXFLAGS", "AR", "RANLIB", "STRIP", "NM")}
        flags = json.dumps(self.cflags.split()).replace('"', "'")
        meson = [sys.executable, self.work / "src/meson/meson.py"]
        self.run([*meson, "setup", "_b", "--cross-file", self.work / "cross.ini", f"--prefix={self.prefix}", "--libdir=lib",
                  "--default-library=static", "--buildtype=release", "--wrap-mode=nodownload", f"-Dc_args={flags}", f"-Dcpp_args={flags}",
                  *args], d, env)
        self.run([self.tools / "bin/ninja", "-C", "_b", f"-j{self.jobs}", "install"], d, env)

    def lib_zlib(self) -> None:
        d = self.unpack("zlib")
        self.run(["./configure", f"--prefix={self.prefix}", "--static"], d, {**self.env, "CHOST": self.t["host"]})
        self.make(d, "libz.a")
        for f in ("zlib.h", "zconf.h"):
            (self.prefix / "include").mkdir(parents=True, exist_ok=True)
            shutil.copy(d / f, self.prefix / "include" / f)
        (self.prefix / "lib/pkgconfig").mkdir(parents=True, exist_ok=True)
        shutil.copy(d / "libz.a", self.prefix / "lib/libz.a")
        shutil.copy(d / "zlib.pc", self.prefix / "lib/pkgconfig/zlib.pc")

    def lib_openssl(self) -> None:
        """Chỉ cho bản Linux: macOS dùng Secure Transport, Windows dùng Schannel. Chứng chỉ gốc đọc của hệ ở /etc/ssl."""
        d = self.unpack("openssl")
        env = {k: v for k, v in self.env.items() if k not in ("CC", "CXX", "AR", "RANLIB", "NM", "STRIP", "CFLAGS", "CXXFLAGS")}
        self.run(["perl", "Configure", "linux-x86_64", f"--cross-compile-prefix={self.cross}", f"--prefix={self.prefix}", "--libdir=lib",
                  "--openssldir=/etc/ssl", "no-shared", "no-tests", "no-apps", "no-docs", "no-module", "no-legacy", "no-engine", "no-dso",
                  "no-comp", "no-quic", "no-ssl3", "no-idea", "no-camellia", "no-seed", "no-aria", "no-sm2", "no-sm3", "no-sm4", "no-gost",
                  "no-whirlpool", "no-cms", "no-ts", "no-srp", *self.cflags.split()], d, env)
        # hai đường dẫn này nằm lại trong file chạy: đừng để là thư mục của máy dựng
        self.make(d, "build_libs", "ENGINESDIR=/usr/lib/engines-3", "MODULESDIR=/usr/lib/ossl-modules", env=env)
        self.run(["make", "install_dev"], d, env)

    def lib_expat(self) -> None:
        self.autotools("expat", "--without-docbook", "--without-examples", "--without-tests", "--without-xmlwf")

    def lib_freetype(self) -> None:
        # hvf: thư viện chữ của riêng macOS mới, libass đã có Core Text lo font hệ thống
        self.autotools("freetype", *(f"--with-{x}=no" for x in ("zlib", "bzip2", "png", "harfbuzz", "brotli")), "ac_cv_header_hvf_Scaler_h=no")

    def lib_fontconfig(self) -> None:
        # đọc cấu hình và font của hệ; bộ nhớ đệm ghi ở thư mục người dùng khi /var/cache không ghi được
        d = self.unpack("fontconfig")
        self.run(["./configure", f"--prefix={self.prefix}", f"--host={self.t['host']}", "--disable-shared", "--enable-static",
                  "--sysconfdir=/etc", "--localstatedir=/var", "--datadir=/usr/share", "--disable-docs", "--disable-nls",
                  "--disable-cache-build", "--with-default-fonts=/usr/share/fonts", "--with-add-fonts=/usr/local/share/fonts",
                  "ac_cv_va_copy=C99"], d)      # phép thử này chạy chương trình vừa dịch, dựng chéo thì không chạy được
        for part in ("fontconfig", "fc-case", "fc-lang", "fc-const", "fc-genericfamily", "src"):
            self.make(d / part)
        self.make(d / "src", "install-libLTLIBRARIES")
        self.make(d / "fontconfig", "install")
        self.make(d, "install-pkgconfigDATA")

    def lib_fribidi(self) -> None:
        self.meson("fribidi", "-Ddocs=false", "-Dbin=false", "-Dtests=false")

    def lib_harfbuzz(self) -> None:
        self.meson("harfbuzz", "--auto-features=disabled", "-Dwith_libstdcxx=false",
                   *(f"-D{x}=disabled" for x in ("raster", "vector", "gpu", "subset", "tests", "docs", "utilities")))

    def lib_libass(self) -> None:
        provider = {"darwin": ["--enable-coretext", "--disable-fontconfig"], "windows": ["--enable-directwrite", "--disable-fontconfig"],
                    "linux": ["--enable-fontconfig"]}[self.t["os"]]
        self.autotools("libass", "--disable-libunibreak", *provider)

    def lib_x264(self) -> None:
        d = self.unpack("x264")
        env = {k: v for k, v in self.env.items() if k not in ("AR", "RANLIB", "STRIP", "NM", "CFLAGS")}
        # Gami luôn ghi 8 bit; video 10 bit đưa vào được ffmpeg đổi về 8 bit trước
        self.run(["./configure", f"--prefix={self.prefix}", f"--host={self.t['host']}", *([f"--cross-prefix={self.cross}"] if self.cross else []),
                  "--enable-static", "--disable-cli", "--disable-opencl", "--bit-depth=8", "--enable-pic",
                  f"--extra-cflags={self.cflags}"], d, env)
        self.make(d, "install", env=env)

    def lib_dav1d(self) -> None:
        self.meson("dav1d", "-Denable_tools=false", "-Denable_tests=false", "-Denable_examples=false")

    # ---------------- ffmpeg
    def configure_line(self, program: str) -> list[str]:
        """Dòng lệnh configure, không có đường dẫn của máy dựng. ffprobe dựng riêng, không có phần ghi và bộ lọc nên nhỏ hơn nhiều."""
        full = program == "ffmpeg"
        tls = {"darwin": ["securetransport"], "windows": ["schannel"], "linux": ["openssl"]}[self.t["os"]]
        libs = ["zlib", "libdav1d", *tls, *(["libx264", "libass", "libfreetype", "libfribidi", "libharfbuzz"] if full else [])]
        if self.t["os"] == "linux" and full:
            libs.append("libfontconfig")
        # tls_schannel.c của ffmpeg 9.1 gọi hàm của udp cả khi không bật dtls, thiếu udp thì không nối được
        parts = {"decoder": DECODERS, "demuxer": DEMUXERS, "protocol": [*PROTOCOLS, *(["udp"] if self.win else [])],
                 **({"encoder": ENCODERS, "muxer": MUXERS, "filter": FILTERS, "indev": ["lavfi"]} if full else {})}
        return ["--prefix=/gami", f"--extra-version=gami{REVISION}", "--enable-gpl", "--enable-version3", "--disable-autodetect",
                "--disable-debug", "--disable-doc", "--disable-everything", "--disable-programs", f"--enable-{program}",
                *([] if full else ["--disable-avdevice"]),
                f"--arch={self.t['cpu']}", f"--target-os={'mingw32' if self.win else self.t['os']}", f"--cc={self.t['cc']}",
                *([f"--cross-prefix={self.cross}"] if self.cross else []), "--enable-cross-compile", "--pkg-config=pkgconf",
                "--pkg-config-flags=--static", "--enable-runtime-cpudetect", "--enable-pthreads" if not self.win else "--enable-w32threads",
                *(["--extra-ldflags=-static"] if self.win else []), *(["--extra-ldflags=-static-libgcc"] if self.t["os"] == "linux" else []),
                *(f"--enable-{x}" for x in libs), "--enable-parsers", "--enable-bsfs",
                *(f"--enable-{kind}={','.join(names)}" for kind, names in parts.items())]

    def ffmpeg(self, program: str) -> list[str]:
        d = self.work / "src/ffmpeg"
        if not d.is_dir():
            self.unpack("ffmpeg")
        b = self.work / f"ffmpeg-{program}"
        b.mkdir()
        line = self.configure_line(program)
        if any("nonfree" in x for x in line):
            raise SystemExit("Không được dựng ffmpeg với nonfree")
        env = {k: v for k, v in self.env.items() if k in self.native or k.startswith(("PKG_CONFIG", "MACOSX"))}
        with (b / "configure.out").open("w") as f:
            # đường dẫn máy dựng nằm ở CFLAGS trong môi trường nên không lọt vào file chạy
            r = subprocess.run(["../src/ffmpeg/configure", *line], cwd=b, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                               env={**env, "CFLAGS": f"-ffile-prefix-map={self.work}=."})
        text = (b / "configure.out").read_text(errors="replace")
        if r.returncode or "did not match anything" in text or "Disabled " in text:
            log = (b / "ffbuild/config.log").read_text(errors="replace")[-3000:] if (b / "ffbuild/config.log").is_file() else ""
            raise SystemExit(f"{log}\n{text}\nconfigure không nhận đủ thành phần, xem {b}/ffbuild/config.log")
        self.missing(b)
        exe = program + (".exe" if self.win else "")
        self.make(b, exe, env=env)
        shutil.copy(b / exe, self.out / exe)
        return line

    def missing(self, b: Path) -> None:
        """configure bỏ qua trong im lặng thứ nó không dựng được (thiếu thư viện…): so lại từng thành phần."""
        text = (b / "config_components.h").read_text()
        on = set(re.findall(r"#define CONFIG_(\w+) 1", text))
        full = b.name.endswith("-ffmpeg")
        want = [(DECODERS, "DECODER"), (DEMUXERS, "DEMUXER"), (PROTOCOLS, "PROTOCOL")]
        if full:
            want += [(ENCODERS, "ENCODER"), (MUXERS, "MUXER"), (FILTERS, "FILTER")]
        if left := [f"{n} ({kind.lower()})" for names, kind in want for n in names if f"{n}_{kind}".upper() not in on]:
            raise SystemExit(f"ffmpeg thiếu: {', '.join(left)}")

    def all(self) -> None:
        for d in (self.work, self.out):
            if d.exists() and any(d.iterdir()):
                raise SystemExit(f"{d} đã có đồ bên trong, xoá trước rồi dựng lại")
            d.mkdir(parents=True, exist_ok=True)
        self.build_tools()
        for lib in self.t["libs"]:
            getattr(self, f"lib_{lib}")()
        lines = {p: self.ffmpeg(p) for p in ("ffmpeg", "ffprobe")}
        cc = subprocess.run([*self.t["cc"].split(), "--version"], capture_output=True, text=True).stdout.splitlines()[0]
        info = {"version": f"{VERSION}-gami{REVISION}", "compiler": cc, "libs": ["ffmpeg", *self.t["libs"]], "configure": lines,
                "files": {f.name: {"sha256": sha256(f), "bytes": f.stat().st_size} for f in sorted(self.out.iterdir()) if f.is_file()}}
        for lib in info["libs"]:
            for f in SOURCES[lib][3]:
                dest = self.out / "licenses" / f"{lib}-{Path(f).name}"
                dest.parent.mkdir(exist_ok=True)
                shutil.copy(self.work / "src" / lib / f, dest)
        if self.win:        # phần nền C của mingw-w64 nằm trong file .exe
            shutil.copy("/usr/share/doc/mingw-w64-x86-64-dev/copyright", self.out / "licenses/mingw-w64-copyright")
        (self.out / "build.json").write_text(json.dumps(info, indent=1) + "\n", encoding="utf-8")
        print(json.dumps(info["files"], indent=1))


def pins() -> dict:
    return json.loads(PINS.read_text(encoding="utf-8")) if PINS.is_file() else {}


def pin(target: str, out: Path) -> None:
    """Ghi bản vừa dựng thành bản được dùng: packaging/build.py chỉ nhận file đúng sha256 này."""
    shutil.copytree(out / "licenses", TEXTS, dirs_exist_ok=True)
    PINS.write_text(json.dumps({**pins(), target: json.loads((out / "build.json").read_text(encoding="utf-8"))}, indent=1, sort_keys=True)
                    + "\n", encoding="utf-8")


def source_bundle(src: Path, dest: Path) -> Path:
    """Mã nguồn tương ứng theo GPL v3 mục 6: mọi tarball, script dựng, dòng configure và trình biên dịch của từng hệ (pins.json)."""
    fetch(src)
    top = f"gami-ffmpeg-{VERSION}-{REVISION}"
    out = dest / f"{top}-source.tar"
    files = [(HERE / n, n) for n in ("build.py", "Dockerfile", "README.md", "pins.json")] + [(src / tarball(n), f"src/{tarball(n)}") for n in SOURCES]
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(out, "w") as tar:
        for path, name in files:
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size, info.mode = path.stat().st_size, 0o644
            with path.open("rb") as f:
                tar.addfile(info, f)
    print(f"{out}  {out.stat().st_size / 1e6:.0f} MB  sha256 {sha256(out)}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", choices=("fetch", "build", "pin", "source"))
    ap.add_argument("target", nargs="?", choices=TARGETS)
    ap.add_argument("--src", type=Path, default=HERE / "src" if (HERE / "src").is_dir() else OUT / "src", help="nơi giữ mã nguồn đã tải")
    ap.add_argument("--work", type=Path, help="thư mục dựng, phải trống")
    ap.add_argument("--out", type=Path, help="nơi đặt file chạy, phải trống")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    a = ap.parse_args()
    if a.do in ("build", "pin") and not a.target:
        ap.error("cần tên hệ")
    out = (a.out or OUT / str(a.target)).resolve()
    if a.do == "fetch":
        fetch(a.src)
    elif a.do == "build":
        fetch(a.src)
        Build(a.target, a.src.resolve(), (a.work or OUT / f"work-{a.target}").resolve(), out, a.jobs).all()
    elif a.do == "pin":
        pin(a.target, out)
    else:
        source_bundle(a.src, a.out or OUT)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
