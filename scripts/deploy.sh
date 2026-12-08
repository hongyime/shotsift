#!/usr/bin/env bash
# Gated red/green deploy for ShotSift on a single Docker host.
#
#   1. build   shotsift:<git-sha>
#   2. stage   run it as <name>-candidate on STAGE_PORT with a throwaway volume
#   3. gate    smoke suite against the candidate  → RED: stop, live untouched
#   4. promote stop live (kept as <name>-previous), start new live on PORT with the real volume
#   5. verify  smoke suite against live            → RED: roll back to <name>-previous
#   6. done    remove <name>-previous, tag image as shotsift:live
#
# Usage: scripts/deploy.sh [--name shotsift] [--port 8080] [--stage-port 8081]
#                          [--bind 127.0.0.1] [--image TAG] [--drill-rollback]
# Needs: docker, git, and a Python with requirements-dev.txt installed ($PYTHON, default .venv/bin/python).
# Reads SHOTSIFT_* settings (including SHOTSIFT_ACCESS_TOKEN) from ./.env if present.
set -euo pipefail

cd "$(dirname "$0")/.."
NAME=shotsift PORT=8080 STAGE_PORT=8081 BIND=${SHOTSIFT_BIND:-127.0.0.1} IMAGE="" DRILL=0
PYTHON=${PYTHON:-.venv/bin/python}
while [[ $# -gt 0 ]]; do
  case "$1" in
    --name) NAME=$2; shift 2 ;;
    --port) PORT=$2; shift 2 ;;
    --stage-port) STAGE_PORT=$2; shift 2 ;;
    --bind) BIND=$2; shift 2 ;;
    --image) IMAGE=$2; shift 2 ;;
    --drill-rollback) DRILL=1; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

# Health checks must hit the address the container is published on.
CHECK_HOST=$BIND
[[ "$BIND" == "0.0.0.0" ]] && CHECK_HOST=127.0.0.1

ENV_ARGS=()
TOKEN=""
if [[ -f .env ]]; then
  ENV_ARGS=(--env-file .env)
  TOKEN=$(grep -E '^SHOTSIFT_ACCESS_TOKEN=' .env | tail -1 | cut -d= -f2- || true)
fi
VOLUME="${NAME}-data"
CANDIDATE="${NAME}-candidate"
PREVIOUS="${NAME}-previous"

log() { printf '[deploy %s] %s\n' "$(date +%H:%M:%S)" "$*"; }

run_container() {  # name port volume image
  docker run -d --name "$1" -p "${BIND}:$2:8080" "${ENV_ARGS[@]}" \
    -v "$3:/data" --read-only --tmpfs /tmp --security-opt no-new-privileges:true \
    --restart unless-stopped "$4" >/dev/null
}

wait_healthy() {  # port
  for _ in $(seq 1 "${HEALTH_TIMEOUT:-60}"); do
    curl -fsS "http://${CHECK_HOST}:$1/readyz" >/dev/null 2>&1 && return 0
    sleep 1
  done
  return 1
}

smoke() {  # port
  [[ "$DRILL" == 1 && "$2" == live ]] && { log "drill: forcing live smoke failure"; return 1; }
  SHOTSIFT_BASE_URL="http://${CHECK_HOST}:$1" SHOTSIFT_SMOKE_TOKEN="$TOKEN" \
    "$PYTHON" -m pytest -m smoke --no-cov -q -p no:cacheprovider tests/smoke
}

# 1. build
if [[ -z "$IMAGE" ]]; then
  SHA=$(git rev-parse --short HEAD)
  [[ -n "$(git status --porcelain -- src models requirements.txt Dockerfile)" ]] && SHA="${SHA}-dirty"
  IMAGE="shotsift:${SHA}"
  log "building $IMAGE"
  docker build -q -t "$IMAGE" --build-arg GIT_SHA="$SHA" . >/dev/null
fi

# 2–3. stage + gate
docker rm -f "$CANDIDATE" >/dev/null 2>&1 || true
STAGE_VOL="${CANDIDATE}-scratch"
docker volume rm -f "$STAGE_VOL" >/dev/null 2>&1 || true
log "staging candidate on :$STAGE_PORT"
cleanup_candidate() { docker rm -f "$CANDIDATE" >/dev/null 2>&1 || true; docker volume rm -f "$STAGE_VOL" >/dev/null 2>&1 || true; }
if ! run_container "$CANDIDATE" "$STAGE_PORT" "$STAGE_VOL" "$IMAGE" \
   || ! wait_healthy "$STAGE_PORT" || ! smoke "$STAGE_PORT" candidate; then
  log "RED: candidate failed its gate; live deployment untouched"
  docker logs --tail 30 "$CANDIDATE" 2>&1 | sed 's/^/  candidate| /' || true
  cleanup_candidate
  exit 1
fi
cleanup_candidate
log "GREEN: candidate passed smoke"

# 4. promote
docker rm -f "$PREVIOUS" >/dev/null 2>&1 || true
HAD_LIVE=0
if docker inspect "$NAME" >/dev/null 2>&1; then
  HAD_LIVE=1
  docker stop "$NAME" >/dev/null
  docker rename "$NAME" "$PREVIOUS"
fi
log "promoting $IMAGE to live on ${BIND}:$PORT"
# 5. verify live, roll back on failure
if ! run_container "$NAME" "$PORT" "$VOLUME" "$IMAGE" || ! wait_healthy "$PORT" || ! smoke "$PORT" live; then
  log "RED: live smoke failed; rolling back"
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  if [[ "$HAD_LIVE" == 1 ]]; then
    docker rename "$PREVIOUS" "$NAME"
    docker start "$NAME" >/dev/null
    wait_healthy "$PORT" && log "rolled back to previous release" || log "ROLLBACK UNHEALTHY: investigate now"
  fi
  exit 1
fi

# 6. done
docker rm -f "$PREVIOUS" >/dev/null 2>&1 || true
docker tag "$IMAGE" shotsift:live
log "GREEN: $IMAGE is live on http://${BIND}:$PORT"
