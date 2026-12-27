# ffmpeg của Gami

Tự dựng `ffmpeg` và `ffprobe` gọn từ mã nguồn đã ghim, thay cho bản của bên khác. Có phần GPL (x264), không bao giờ có phần "nonfree",
nên được phân phối lại theo GPL v3 **khi giao kèm mã nguồn**.

- `build.py`: nguồn đã ghim (sha256), thành phần được bật, cách dựng cho bốn hệ.
- `pins.json`: sha256, dòng configure và trình biên dịch của bản được dùng. `packaging/build.py` chỉ nhận file đúng mã này.
- `Dockerfile`: môi trường dựng chéo cho Linux và Windows.
- Giấy phép của các thư viện: `packaging/licenses/ffmpeg/`, do lệnh `pin` chép ra từ mã nguồn.

## Dựng

Cần Python 3.10 trở lên và khoảng 2 GB chỗ trống. Trên Mac cần Xcode, không cần Homebrew.

```bash
python packaging/ffmpeg/build.py build mac-arm64        # hoặc mac-x64; thêm --jobs 3 để chừa CPU
python packaging/ffmpeg/build.py pin mac-arm64          # nhận bản vừa dựng
```

Linux và Windows, máy dựng là hệ nào cũng được:

```bash
docker build -t gami-ffmpeg-build packaging/ffmpeg
python packaging/ffmpeg/build.py fetch
for he in linux-x64 win-x64; do
  docker run --rm --network none -v "$PWD/packaging/ffmpeg:/ff:ro" -v "$PWD/build/ffmpeg:/out" gami-ffmpeg-build \
    python3 -B /ff/build.py build $he --src /out/src --work /work --out /out/$he
  python packaging/ffmpeg/build.py pin $he
done
```

Dựng lại từ đầu thì xoá `build/ffmpeg/<hệ>` và `build/ffmpeg/work-<hệ>` trước. Cùng nguồn và cùng trình biên dịch thì ra đúng file cũ;
khác bản Xcode thì sha256 khác, phải `pin` lại và đăng lại mã nguồn.

Đổi ffmpeg, thư viện hay thành phần thì tăng `REVISION`, dựng lại và ghim lại **cả bốn hệ**, rồi chạy test với bản mới:

```bash
PATH="$PWD/build/ffmpeg/mac-arm64:$PATH" GAMI_FFMPEG_SUBS="$PWD/build/ffmpeg/mac-arm64/ffmpeg" \
  .venv/bin/python -m unittest tests.test_video tests.test_subtitles tests.test_watermark tests.test_link_jobs tests.test_assets
```

## Giao mã nguồn

```bash
python packaging/ffmpeg/build.py source     # build/ffmpeg/gami-ffmpeg-<bản>-source.tar
```

Gói này đủ mọi tarball, script, dòng configure và tên trình biên dịch cho cả bốn hệ. Dựng lại từ gói: giải nén, rồi chạy
`python build.py build <hệ> --work <thư mục trống> --out <thư mục trống>` (Linux, Windows thì trong Docker như trên). Chạy sau khi đã ghim các hệ sẽ giao. Người bán đăng gói
lên chỗ của mình, điền địa chỉ vào `SOURCE_URL` trong `packaging/licenses.py`, và giữ nó ở đó chừng nào còn phân phối bản ffmpeg này. Muốn GitHub
Actions dùng bản tự dựng thì đăng cả file chạy rồi điền `OWN_FFMPEG_URL` trong `packaging/build.py`; để trống thì Actions vẫn lấy bản của
bên khác và tên bộ cài vẫn có `-chua-duoc-ban`.

## Có gì bên trong

Đối chiếu từ mọi chỗ gọi ffmpeg trong `gami/`. Danh sách đầy đủ ở đầu `build.py`.

| Phần | Bật | Vì sao |
|---|---|---|
| Đọc hình | H.264, HEVC, AV1 (dav1d), VP8, VP9, MPEG-4, H.263, MPEG-1/2, VC-1/WMV, ProRes, APV, DNxHD, CineForm, MJPEG… | Clip điện thoại, máy quay, video tải về; 8 và 10 bit |
| Đọc tiếng | AAC, MP3, Opus, Vorbis, FLAC, ALAC, AC-3, E-AC-3, DTS, AMR, WMA, PCM… | Như trên |
| Đọc ảnh | PNG, JPEG, WebP, GIF, BMP, TIFF | Logo, ảnh |
| File vào | MP4/MOV/3GP, MKV/WebM, AVI, TS, MPG, FLV, WMV, Ogg… | |
| Ghi ra | H.264 (x264), AAC, JPEG, PNG, PCM; MP4, MOV, MKV, WebM, TS, WAV | Mọi thứ Gami ghi ra |
| Bộ lọc | Đúng những bộ lọc trong mã, phụ đề `ass`, chuẩn âm lượng `loudnorm`, và vài bộ lọc dựng video thường gặp | |
| Mạng | http, https | `gami/drive.py` đọc thông tin video Google Drive mà không tải cả file |

**Cố ý không có:**

- **x265.** Gami không ghi HEVC ở đâu cả. Đọc HEVC dùng bộ giải mã sẵn có của ffmpeg, không cần x265.
- **HLS, DASH.** File tên `.mp4` mà ruột là danh sách phát thì ffmpeg không mở được địa chỉ hay file khác. yt-dlp tự tải HLS; chỉ buổi phát trực
  tiếp cần ffmpeg có HLS.
- **Mã hoá bằng phần cứng, thiết bị thu, `drawtext`.** Mã không dùng.

`ffprobe` dựng riêng, không có phần ghi và bộ lọc nên nhỏ hơn. Kết nối https kiểm chứng chỉ (bản 6.0 cũ thì không): macOS dùng Secure Transport,
Windows dùng Schannel, Linux dùng OpenSSL với chứng chỉ của hệ ở `/etc/ssl`.

## Chữ ký của mã nguồn

Kiểm bằng gpg ngày 27/12/2026, lúc ghim sha256.

| Gói | Chữ ký |
|---|---|
| ffmpeg, openssl | Đúng, dấu khoá khớp với trang chính thức của họ |
| dav1d | Đúng, bằng khoá phát hành của VideoLAN (khoá đã quá hạn) |
| libass, freetype, expat, zlib, meson | Đúng, khoá lấy từ máy chủ khoá, chưa đối chiếu dấu khoá với trang chính thức |
| fontconfig | Không có chữ ký; sha256 khớp với file `.sha256sum` họ đăng |
| zlib | Ngoài chữ ký, sha256 khớp với trang zlib.net |
| x264, harfbuzz, fribidi, nasm, ninja, pkgconf | Không có chữ ký; tải qua https từ trang gốc |
