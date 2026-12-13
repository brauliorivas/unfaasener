#!/usr/bin/env bash
set -e

for worker in Flip Rotate Filter Greyscale Resize; do
    docker run -d --user bin --memory 256m \
        --cpu-period 100000 --cpu-quota 100000 \
        "name:ImageProcessing_$worker" tail -F /etc/hosts
done
