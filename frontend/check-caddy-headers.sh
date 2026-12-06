#!/usr/bin/env bash
# Checks the security headers of the production Caddyfile on a real Caddy (CI job `docker`).
# A backend response that allows framing (SAMEORIGIN, the PDF preview in the portal, #65) keeps
# it; every other response gets X-Frame-Options: DENY. Caddy's own default would overwrite it.
set -euo pipefail
cd "$(dirname "$0")"

WORK=$(mktemp -d)
NET="caddycheck-$$"
cleanup() {
  docker rm -f "$NET-caddy" "$NET-stub" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

# The security_headers snippet as it is, in front of a stub backend and a static file.
python3 - "$WORK" <<'EOF'
import sys
src = open("Caddyfile").read()
start = src.index("(security_headers) {")
end = src.index("\n}\n", start) + 3
open(f"{sys.argv[1]}/Caddyfile", "w").write(src[start:end] + """
:8099 {
	import security_headers
	@backend path /api/*
	handle @backend {
		reverse_proxy stub:8098
	}
	handle {
		root * /srv/site
		file_server
	}
}
""")
EOF
mkdir "$WORK/site" && echo ok > "$WORK/site/index.html"
cat > "$WORK/stub.py" <<'EOF'
from http.server import BaseHTTPRequestHandler, HTTPServer
class Stub(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        if self.path == "/api/frame":
            self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        self.wfile.write(b"x")
HTTPServer(("0.0.0.0", 8098), Stub).serve_forever()
EOF

docker network create "$NET" >/dev/null
docker run -d --name "$NET-stub" --network "$NET" --network-alias stub \
  -v "$WORK/stub.py:/stub.py:ro" python:3-alpine python /stub.py >/dev/null
docker run -d --name "$NET-caddy" --network "$NET" -p 127.0.0.1::8099 \
  -v "$WORK/Caddyfile:/etc/caddy/Caddyfile:ro" -v "$WORK/site:/srv/site:ro" caddy:2-alpine >/dev/null
PORT=$(docker port "$NET-caddy" 8099 | head -1 | cut -d: -f2)

frame() {
  for _ in $(seq 1 30); do
    if value=$(curl -fsS -D - -o /dev/null "http://127.0.0.1:$PORT$1" 2>/dev/null); then
      echo "$value" | tr -d '\r' | sed -n 's/^[Xx]-[Ff]rame-[Oo]ptions: //p'
      return
    fi
    sleep 1
  done
  echo "Caddy neodpovídá na $1" >&2
  return 1
}

fail=0
check() {
  local got
  got=$(frame "$1")
  if [[ "$got" == "$2" ]]; then echo "ok   $1: $got"; else echo "FAIL $1: '$got', čekáno '$2'"; fail=1; fi
}
check /api/frame SAMEORIGIN
check /api/plain DENY
check / DENY
exit $fail
