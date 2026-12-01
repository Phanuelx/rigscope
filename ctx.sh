#!/usr/bin/env bash
# Switch how the local Qwen server runs, and keep every client in sync.
#
#   ./ctx.sh fast        tensor split, 32K ctx  -> ~35 tok/s  (short agent tasks)
#   ./ctx.sh long        layer split, 131K ctx -> ~6.7 tok/s (whole-repo / long docs)
#   ./ctx.sh 32768       layer split at any explicit size
#   ./ctx.sh 65536 | 131072 | 262144
#
# Updates the systemd unit, Hermes and dsh, then restarts and verifies.
set -euo pipefail

ARG="${1:-}"
UNIT="$HOME/.config/systemd/user/qwen3.8.service"
HERMES="$HOME/.hermes/config.yaml"
DSH="$HOME/.dsh/profiles/web/cordis.patch.yml"

case "$ARG" in
  fast) MODE=tensor; SIZE=32768 ;;
  long) MODE=layer;  SIZE=131072 ;;
  32768|65536|131072|262144) MODE=layer; SIZE="$ARG" ;;
  *) echo "usage: $0 {fast|long|32768|65536|131072|262144}" >&2; exit 1 ;;
esac

# Output cap: a quarter of the window, never more than 32768.
MAXTOK=$(( SIZE / 4 )); [[ $MAXTOK -gt 32768 ]] && MAXTOK=32768

for f in "$UNIT" "$HERMES" "$DSH"; do
  [[ -f "$f" ]] || { echo "missing $f" >&2; exit 1; }
done

# --- systemd unit -----------------------------------------------------------
if grep -q '^Environment=MODE=' "$UNIT"; then
  sed -i "s/^Environment=MODE=.*/Environment=MODE=$MODE/" "$UNIT"
else
  sed -i "/^Environment=CTX=/i Environment=MODE=$MODE" "$UNIT"
fi
sed -i "s/^Environment=CTX=.*/Environment=CTX=$SIZE/" "$UNIT"

# --- Hermes -----------------------------------------------------------------
sed -i "s/^\(  context_length:\).*/\1 $SIZE/" "$HERMES"

# --- dsh --------------------------------------------------------------------
sed -i -E "s/^(        defaultContextWindow:) .*/\1 $SIZE/; s/^(        defaultMaxTokens:) .*/\1 $MAXTOK/" "$DSH"
sed -i -E "s/^(            contextWindow:) .*/\1 $SIZE/; s/^(            maxTokens:) .*/\1 $MAXTOK/" "$DSH"

# --- restart ----------------------------------------------------------------
systemctl --user daemon-reload
systemctl --user restart qwen3.8

for i in $(seq 1 150); do
  if curl -sf http://127.0.0.1:8080/health >/dev/null 2>&1; then
    ACTUAL=$(curl -s http://127.0.0.1:8080/props \
      | python3 -c "import json,sys;print(json.load(sys.stdin)['default_generation_settings']['n_ctx'])")
    echo "mode=$MODE context=$ACTUAL maxTokens=$MAXTOK"
    echo "restart 'dsh web' and start a new Hermes session to pick up the new window."
    exit 0
  fi
  if ! systemctl --user is-active --quiet qwen3.8; then
    echo "server died; last log:" >&2
    journalctl --user -u qwen3.8 -n 15 --no-pager >&2
    exit 1
  fi
  sleep 2
done

echo "server did not become healthy; check: journalctl --user -u qwen3.8 -n 50" >&2
exit 1
