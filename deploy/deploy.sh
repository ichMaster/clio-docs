#!/usr/bin/env bash
# Put an image on the server and start it. Run it on the owner's computer; docs/DEPLOY.md explains it.
#
#   deploy/deploy.sh [--dry-run] [<image tag>]
#
# The tag is `vA.B.C` or `sha-<first 7 characters of a commit>`; without it, the current commit is used.
# The server is the SSH name in $CLIO_SERVER or in the file deploy/.server, which git ignores.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

dry_run=no
tag=
for argument in "$@"; do
  case "$argument" in
    --dry-run) dry_run=yes ;;
    -*)
      echo "deploy: unknown option '$argument'" >&2
      exit 1
      ;;
    *)
      if [ -n "$tag" ]; then
        echo "deploy: only one image tag is possible, got '$tag' and '$argument'" >&2
        exit 1
      fi
      tag="$argument"
      ;;
  esac
done
tag="${tag:-sha-$(git rev-parse HEAD | cut -c1-7)}"
if ! [[ "$tag" =~ ^(v[0-9]+\.[0-9]+\.[0-9]+|sha-[0-9a-f]{7})$ ]]; then
  echo "deploy: '$tag' is not an image tag (vA.B.C or sha-1234567)" >&2
  exit 1
fi
server="${CLIO_SERVER:-$(cat deploy/.server 2>/dev/null || true)}"
if [ -z "$server" ]; then
  echo "deploy: write the SSH name of the server to deploy/.server, or set CLIO_SERVER" >&2
  exit 1
fi

echo "deploy: $tag to $server"
if [ "$dry_run" = no ]; then
  ssh "$server" 'mkdir -p ~/clio-docs/data'
  scp -q deploy/compose.yaml "$server:clio-docs/compose.yaml.new"
fi

ssh "$server" bash -s -- "$tag" "$dry_run" <<'REMOTE'
set -euo pipefail
tag="$1" dry_run="$2" image=ghcr.io/ichmaster/clio-docs

cd ~/clio-docs 2>/dev/null || { echo "deploy: the first deployment: ~/clio-docs does not exist yet"; exit 0; }
running="$(sed -n 's/^CLIO_IMAGE_TAG=//p' .env 2>/dev/null || true)"
echo "deploy: now running: ${running:-nothing}"
# The file working-tags has the last two tags whose /health answered, the newest first. A version
# that failed is not in it, so it is never the one to go back to.
previous="$({ grep -vxF -e "$tag" working-tags 2>/dev/null || true; } | sed -n 1p)"
if [ ! -f clio.env ]; then
  echo "deploy: ~/clio-docs/clio.env is missing, see docs/DEPLOY.md" >&2
  exit 1
fi
# Before version 28, Docker let the local network reach a port published on 127.0.0.1. A device there
# could then write its own X-Forwarded-For and try any number of passwords.
docker_version="$(docker version --format '{{.Server.Version}}')"
if [ "${docker_version%%.*}" -lt 28 ]; then
  echo "deploy: Docker $docker_version is too old, version 28 or newer is needed" >&2
  exit 1
fi
if [ "$dry_run" = yes ]; then
  echo "deploy: --dry-run: nothing was changed; $tag would be pulled and started"
  exit 0
fi

failed() {
  docker compose logs --tail 30 >&2 || true
  echo "deploy: FAILED: $1" >&2
  [ -z "$previous" ] || echo "deploy: to go back: deploy/deploy.sh $previous" >&2
  exit 1
}

# Until the image is here, the running service is not touched.
CLIO_IMAGE_TAG="$tag" docker compose -f compose.yaml.new pull --quiet
chmod 600 clio.env
mv compose.yaml.new compose.yaml
echo "CLIO_IMAGE_TAG=$tag" > .env
docker compose up --detach --quiet-pull || failed "the container does not start"

healthy=no
for _ in $(seq 1 60); do
  if [ "$(curl --silent --max-time 2 http://127.0.0.1:8220/health)" = '{"status":"ok"}' ]; then
    healthy=yes
    break
  fi
  sleep 1
done
[ "$healthy" = yes ] || failed "/health does not answer"

printf '%s\n' "$tag" $previous > working-tags

# Keep this image and the previous one that worked. Only images of Clio Docs are removed.
docker images "$image" --format '{{.Tag}}' | { grep -vxF -e "$tag" -e "${previous:-$tag}" -e '<none>' || true; } |
  while read -r old; do docker rmi "$image:$old" >/dev/null || true; done
echo "deploy: OK: $tag runs and /health answers"
REMOTE
