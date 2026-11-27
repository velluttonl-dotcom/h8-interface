#!/bin/bash
# Serve the browser version locally. Opening index.html straight from Finder
# will not work: a wasm page has to come from a web server.
#
#   ./serve.sh          http://localhost:8800
#   ./serve.sh 9000     another port
#   ./serve.sh --lan    also print the address other devices on your wifi can use
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
# site/ is what build.sh produces; a fresh clone only has the published copy
if [ -d "$ROOT/site" ]; then cd "$ROOT/site"; else cd "$ROOT/docs/demo"; fi

PORT=8800
LAN=0
for a in "$@"; do
    case "$a" in
        --lan) LAN=1 ;;
        [0-9]*) PORT=$a ;;
    esac
done

# The simulated scale and the UI's storage, on the port the helper uses on the
# machine. Without it the Scale panel reads "service not running" and nothing is
# remembered between reloads.
if ! curl -s --max-time 1 -o /dev/null http://127.0.0.1:8765/weight; then
    python3 "$ROOT/scale_sim.py" 8765 &
    SIM=$!
    trap 'kill $SIM 2>/dev/null' EXIT
    sleep 1
fi

echo "http://localhost:$PORT"
if [ "$LAN" = 1 ]; then
    ip=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)
    [ -n "$ip" ] && echo "http://$ip:$PORT   (phones and tablets on the same wifi)"
    echo "note: the simulated scale only answers on this Mac, so a phone sees no scale"
fi
echo "Ctrl-C to stop."
python3 -m http.server "$PORT" --bind 0.0.0.0
