#!/bin/sh
# Pasang Blender headless + ffmpeg + xvfb (Ubuntu/Debian).
set -e
if command -v blender >/dev/null 2>&1; then
  blender --version | head -1
else
  sudo apt-get update -q
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q \
    --no-install-recommends blender ffmpeg xvfb
  blender --version | head -1
fi
# Alternatif versi lebih baru: tarball resmi dari
# https://download.blender.org/release/ (ekstrak, set BLENDER_BIN ke binernya).
echo "Siap. Jalankan: python3 mcp_server.py"
