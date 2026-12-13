#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
build_dir="$(mktemp -d)"
trap 'rm -rf -- "$build_dir"' EXIT

for file in Dockerfile init.sh vmExeModule.json; do
    ln -s -- "$script_dir/$file" "$build_dir/$file"
done
cd -- "$build_dir"

for worker in Flip Rotate Filter Greyscale Resize; do
    function_name="ImageProcessing_$worker"
    printf 'Building %s\n' "$function_name"
    if ! python "$script_dir/vmContainerizer.py" "$function_name"; then
        printf '\nBuild failed for %s. See %s/output2.log.\n' "$function_name" "$script_dir" >&2
        exit 1
    fi
    printf '\nBuilt name:%s\n' "$function_name"
done
