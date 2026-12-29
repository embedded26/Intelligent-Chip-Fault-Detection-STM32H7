#!/usr/bin/env bash
# Fetches TensorFlow Lite Micro and compiles it with CMSIS-NN for the Cortex-M7.
# Usage: tools/build-tflm.sh FOLDER
set -euo pipefail

commit=0afb6241d6e1e08e2f09efc4db2ba9eda538794c
folder=${1:?usage: $0 FOLDER}
make_folder=tensorflow/lite/micro/tools/make

# This script decides what is built, so its own checksum is the version
version=$(sha256sum "$0" | cut -d' ' -f1)
mkdir -p "$folder"
if [ -f "$folder/libtensorflow-microlite.a" ] && [ "$(cat "$folder/version" 2>/dev/null)" = "$version" ]; then
    touch "$folder/libtensorflow-microlite.a"
    exit 0
fi
cd "$folder"
if [ ! -d .git ]; then
    git init -q
    git remote add origin https://github.com/tensorflow/tflite-micro
fi
git cat-file -e "$commit^{commit}" 2>/dev/null || git fetch -q --depth 1 origin "$commit"
git -c advice.detachedHead=false checkout -q -f "$commit"

compiler=$(dirname "$(command -v arm-none-eabi-g++)")/
# TensorFlow on the PC rounds twice. With the same setting the chip returns the same bytes
make -j"$(nproc)" -f $make_folder/Makefile \
    TARGET=cortex_m_generic TARGET_ARCH=cortex-m7+fp OPTIMIZED_KERNEL_DIR=cmsis_nn \
    TARGET_TOOLCHAIN_ROOT="$compiler" BUILD_TYPE=release TFLITE_SINGLE_ROUNDING=0 microlite > build.log 2>&1 ||
    { tail -20 build.log; exit 1; }
cp gen/cortex_m_generic_cortex-m7+fp_release_cmsis_nn_gcc/lib/libtensorflow-microlite.a .
echo "$version" > version
echo "ok: $folder/libtensorflow-microlite.a"
