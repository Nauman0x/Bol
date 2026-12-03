#!/usr/bin/env bash
# start_demo.sh : bring the public demo back after a reboot (run from Git Bash on Windows, repo root or anywhere).
# Needs the v2 llama-server on :8080 in WSL (urdu-llm/scripts/serve_v2.sh). Starts the proxy (:8095) and a new
# Cloudflare quick tunnel, then points Vercel's TUNNEL_URL at the new tunnel and redeploys.
set -e
WEB="$(cd "$(dirname "$0")/web" && pwd)"
TMP=$(mktemp); cat > "$TMP" <<'EOF'
cd ~/urdu-llm
[ -f demo.key ] || (umask 077; head -c 24 /dev/urandom | base64 | tr -d '/+=' > demo.key)
pkill -f "demo/proxy.py"; pkill -f "cloudflared tunnel"; sleep 1
DEMO_KEY=$(cat demo.key) setsid nohup ~/bol-venv/bin/python /mnt/c/Users/Ehtesham/Bol/urdu-llm/demo/proxy.py > ~/demo-proxy.log 2>&1 &
setsid nohup ~/bin/cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8095 > ~/demo-tunnel.log 2>&1 &
for i in $(seq 1 40); do u=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' ~/demo-tunnel.log | head -1); [ -n "$u" ] && break; sleep 1; done
echo "$u" > demo.tunnel; echo "$u"
EOF
TUN=$(MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash "/mnt/$(cygpath -m "$TMP" | sed 's|^\(.\):|\L\1|')" | tail -1 | tr -d '\r')
rm -f "$TMP"
[ -n "$TUN" ] || { echo "tunnel did not start; see ~/demo-tunnel.log in WSL"; exit 1; }
cd "$WEB"
printf '%s' "$TUN" | vercel env add TUNNEL_URL production --force >/dev/null
vercel deploy --prod --yes >/dev/null
echo "demo live at https://bol-urdish-demo.vercel.app (tunnel $TUN)"
