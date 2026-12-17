#!/usr/bin/env bash
set -euo pipefail
IMAGE="${1:-devsecops-lab-api}"
TAR="$(mktemp --suffix=.tar)"
trap 'rm -f "$TAR"' EXIT
docker save "$IMAGE" -o "$TAR"
docker run --rm -v "$TAR":/image.tar:ro -v trivy-cache:/root/.cache \
  aquasec/trivy:latest image --input /image.tar \
  --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1
