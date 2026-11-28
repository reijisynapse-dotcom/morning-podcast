#!/bin/sh
# VOICEVOX (青山龍星) の生成に必要なファイルを公式リリース等から取得し、ハッシュを確認して入れる。
# 利用規約: https://voicevox.hiroshiba.jp/term/  https://github.com/VOICEVOX/voicevox_vvm
set -eu
DIR="${VOICE_DIR:-$HOME/.cache/morning-podcast-voice}"
mkdir -p "$DIR/ort" "$DIR/dict"
DIR=$(cd "$DIR" && pwd)
cd "$DIR"
GH=https://github.com
WHL=voicevox_core-0.17.0-cp310-abi3-manylinux_2_34_x86_64.whl
get() { [ -f "$2" ] || curl -sSfL --retry 3 -o "$2" "$1"; echo "$3  $2" | sha256sum -c -; }
get $GH/VOICEVOX/voicevox_core/releases/download/0.17.0/$WHL $WHL 74891252a53749a679d327e5b52737bae2107d47ccda9abc3d69071d34792965
get $GH/VOICEVOX/onnxruntime-builder/releases/download/voicevox_onnxruntime-1.17.3/voicevox_onnxruntime-linux-x64-1.17.3.tgz ort.tgz 72b5287fdd48dc833a9929f6e9e3826e793b54ce1202181be93f63823a222f58
get $GH/r9y9/open_jtalk/releases/download/v1.11.1/open_jtalk_dic_utf_8-1.11.tar.gz dict.tar.gz fe6ba0e43542cef98339abdffd903e062008ea170b04e7e2a35da805902f382a
get $GH/VOICEVOX/voicevox_vvm/releases/download/0.16.4/15.vvm 15.vvm 1caa2a42417f6b9bbb1a3c8ec1370724d7e153862b4d12f8c317c4e37cea786f
tar -xzf ort.tgz -C ort
tar -xzf dict.tar.gz -C dict
cd /
pip install --break-system-packages -q "$DIR/$WHL" soundfile numpy pillow
command -v ffmpeg >/dev/null || { echo "ffmpeg が必要です"; exit 1; }
echo "voice ready: $DIR"
