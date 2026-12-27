# Môi trường dựng ffmpeg cho Linux và Windows (dựng chéo, máy dựng là chip nào cũng được). Cách dùng: README.md cùng thư mục.
# Ubuntu 22.04 có glibc 2.35, đúng mức thấp nhất mà gói .deb của Gami đòi (packaging/build.py).
FROM ubuntu:22.04@sha256:f8094bc50f643efc04935a4bc01e4050c7e117cfaefc6653c8215aa876f7762f
RUN apt-get update && apt-get install -y --no-install-recommends build-essential gperf perl python3 xz-utils \
        gcc-mingw-w64-x86-64 g++-mingw-w64-x86-64 \
        $([ "$(dpkg --print-architecture)" = amd64 ] || echo gcc-x86-64-linux-gnu g++-x86-64-linux-gnu) \
    && rm -rf /var/lib/apt/lists/*
