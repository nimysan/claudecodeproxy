#!/bin/bash
# Build and test each image. Logs go to $KIROCREW_SCRATCH. No ports published, no login.
L=$KIROCREW_SCRATCH
cd "$(dirname "$0")"
build() { # tag file platform base
  docker build --platform "$3" --build-arg "BASE=$4" -f "$2" -t "cotv-$1" . > "$L/build-$1.log" 2>&1
  echo "$1 build rc=$?"
}
test_img() { # tag platform
  for m in none 2g 1g; do
    echo "== $1 mem=$m"
    if [ "$m" = none ]; then
      docker run --rm --platform "$2" "cotv-$1" claude --version 2>&1 | tail -5
    else
      docker run --rm --platform "$2" --memory="$m" "cotv-$1" claude --version 2>&1 | tail -5
    fi
  done
  echo "== $1 --help"
  docker run --rm --platform "$2" "cotv-$1" claude --help 2>&1 | head -8
}
build deb-arm64 Dockerfile.debian linux/arm64 arm64v8/debian:bookworm-slim
build alp-arm64 Dockerfile.alpine linux/arm64 arm64v8/alpine
build deb-amd64 Dockerfile.debian linux/amd64 debian:bookworm-slim
build alp-amd64 Dockerfile.alpine linux/amd64 alpine
build deb-armv7 Dockerfile.debian linux/arm/v7 arm32v7/debian:bookworm-slim
test_img deb-arm64 linux/arm64
test_img alp-arm64 linux/arm64
test_img deb-amd64 linux/amd64
test_img alp-amd64 linux/amd64
