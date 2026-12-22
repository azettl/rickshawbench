#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
for t in threejs blender; do
    docker build --target "$t" -f runner/Dockerfile -t "rickshawbench-$t:1" .
done
