#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
name=ovr-review-geometry-local
image=ovr-security-review-local:geometry1
if ! command -v docker >/dev/null; then
  if [[ -x /Applications/Docker.app/Contents/Resources/bin/docker ]]; then
    export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
  else
    echo "Install Docker Desktop for Mac (Apple silicon), then run this launcher again."
    exit 1
  fi
fi
if ! docker info >/dev/null 2>&1; then
  open -a Docker
  echo "Waiting for Docker Desktop. Complete its setup if prompted."
  for ((i=0;i<90;i++)); do
    if docker info >/dev/null 2>&1; then break; fi
    sleep 2
  done
  docker info >/dev/null
fi
configure_mail(){
  docker run --rm -it --platform linux/amd64 -v ovr-review-local-keys:/data "$image" python /app/configure_review_mail.py
}
stop_previous(){
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-review-clinical-local 2>/dev/null || true)" == "clinical1" ]]; then
    docker stop ovr-review-clinical-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-review-atlas-local 2>/dev/null || true)" == "atlas1" ]]; then
    docker stop ovr-review-atlas-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-review-focus-local 2>/dev/null || true)" == "focus1" ]]; then
    docker stop ovr-review-focus-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-review-studio-local 2>/dev/null || true)" == "studio1" ]]; then
    docker stop ovr-review-studio-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-review-polish-local 2>/dev/null || true)" == "polish1" ]]; then
    docker stop ovr-review-polish-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-review-actions-local 2>/dev/null || true)" == "actions1" ]]; then
    docker stop ovr-review-actions-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-about-local 2>/dev/null || true)" == "about1" ]]; then
    docker stop ovr-about-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-quality-local 2>/dev/null || true)" == "quality1" ]]; then
    docker stop ovr-quality-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-staff-local 2>/dev/null || true)" == "staff1" ]]; then
    docker stop ovr-staff-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-workflow-local 2>/dev/null || true)" == "flow1" ]]; then
    docker stop ovr-workflow-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-directory-local 2>/dev/null || true)" == "dir1" ]]; then
    docker stop ovr-directory-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-security-password-local 2>/dev/null || true)" == "pwd1" ]]; then
    docker stop ovr-security-password-local >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-security-review-mail 2>/dev/null || true)" == "mail1" ]]; then
    docker stop ovr-security-review-mail >/dev/null
  fi
  if [[ "$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' ovr-security-review-local 2>/dev/null || true)" == "be2267a" ]]; then
    docker stop ovr-security-review-local >/dev/null
  fi
}
if docker container inspect "$name" >/dev/null 2>&1; then
  label=$(docker inspect -f '{{index .Config.Labels "ovr.local.review"}}' "$name")
  [[ "$label" == "geometry1" ]] || { echo "Container name is already in use."; exit 1; }
  if [[ "${1:-}" == "--smtp" ]]; then configure_mail; docker stop "$name" >/dev/null; fi
  stop_previous
  docker start "$name" >/dev/null
else
  docker build --platform linux/amd64 -t "$image" .
  docker run --rm -it --platform linux/amd64 -v ovr-review-local-keys:/data "$image" python -c '
import getpass, json, os, secrets, tempfile
from pathlib import Path
import app
p=Path("/data/settings.json")
if not p.exists():
    while True:
        first=getpass.getpass("Choose a temporary password for ovr-admin: ")
        if not app.identity.password_ok(first,app.ADMIN_USERNAME,None):
            print("Use 8 to 128 characters and avoid common passwords and your username.")
            continue
        if first==getpass.getpass("Confirm temporary password: "):
            break
        print("Passwords did not match. Try again.")
    with tempfile.NamedTemporaryFile(mode="w",dir=p.parent,delete=False) as f:
        json.dump(dict(OVR_DB_KEY=secrets.token_hex(32),OVR_ADMIN_HASH=app.stored_password(first)),f)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.link(f.name,p)
    finally:
        os.unlink(f.name)
print("Local configuration is ready.")
'
  if [[ "${1:-}" == "--smtp" ]]; then configure_mail; fi
  stop_previous
  docker run -d --platform linux/amd64 --name "$name" --label ovr.local.review=geometry1 \
    -p 127.0.0.1::8765 -e OVR_PUBLIC=0 \
    -v ovr-review-local-keys:/keys:ro -v ovr-review-local-db:/data "$image" python -c '
import json, os, sys
from pathlib import Path
os.environ.update(json.loads(Path("/keys/settings.json").read_text()))
os.execv(sys.executable,[sys.executable,"app.py"])
' >/dev/null
fi
address=$(docker port "$name" 8765/tcp)
url="http://$address"
for ((i=0;i<60;i++)); do
  if curl --noproxy '*' -fsS --max-time 2 "$url/healthz" >/dev/null 2>&1; then
    echo "OVR is ready: $url"
    open "$url"
    exit 0
  fi
  sleep 1
done
echo "Startup did not complete. Application log:"
docker logs --tail 30 "$name"
exit 1
