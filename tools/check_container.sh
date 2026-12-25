#!/usr/bin/env bash
# Start the image and check that /health answers. Usage: tools/check_container.sh <image>
set -euo pipefail

image="${1:?usage: tools/check_container.sh <image>}"
name="clio-docs-check-$$"
trap 'docker rm --force --volumes "$name" >/dev/null 2>&1 || true' EXIT

docker run --detach --name "$name" --publish 127.0.0.1::8220 "$image" >/dev/null
address="http://$(docker port "$name" 8220/tcp | head -1)"

for _ in $(seq 1 60); do
  if [ "$(curl --silent --max-time 2 "$address/health")" = '{"status":"ok"}' ]; then
    echo "check_container: /health answers"
    exit 0
  fi
  sleep 0.5
done
echo "check_container: /health does not answer" >&2
docker logs "$name" >&2
exit 1
