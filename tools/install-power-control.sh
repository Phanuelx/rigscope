#!/usr/bin/env bash
# Install the GPU power-limit control (dashboard button + boot persistence).
#
#   sudo /path/to/rigscope/install-power-control.sh
#
# Idempotent. It:
#   1. installs /usr/local/sbin/nvidia-power            (root:root 0755)
#   2. seeds /etc/nvidia-power-limits.json from the *current* limits (once)
#   3. writes /etc/sudoers.d/99-nvidia-power            (validated with visudo)
#   4. rewrites nvidia-powercap.service to re-apply the saved file at boot
#   5. disables the old, conflicting nvidia-powerlimit.service (130 W)
#   6. restarts the dashboard so the new controls appear
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "run me with sudo:  sudo $0" >&2
  exit 1
fi

if [ -z "${SUDO_USER:-}" ] || [ "$SUDO_USER" = "root" ]; then
  echo "run this as your desktop user: sudo $0" >&2
  exit 1
fi
TARGET_USER="$SUDO_USER"
DASHBOARD_UNIT="${RIGSCOPE_DASHBOARD_UNIT:-llm-dashboard}"
TARGET_UID="$(id -u "$TARGET_USER")"

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HELPER_SRC="$SRC_DIR/nvidia_power.py"
HELPER=/usr/local/sbin/nvidia-power
CONF=/etc/nvidia-power-limits.json
STAMP="$(date +%Y%m%d-%H%M%S)"

[ -f "$HELPER_SRC" ] || { echo "missing $HELPER_SRC" >&2; exit 1; }

echo "==> installing helper"
install -D -m 0755 -o root -g root "$HELPER_SRC" "$HELPER"

echo "==> seeding saved limits"
if [ -f "$CONF" ]; then
  echo "    $CONF already exists, left untouched"
else
  "$HELPER" snapshot
fi

echo "==> sudoers rule for $TARGET_USER"
SUDOERS=/etc/sudoers.d/99-nvidia-power
TMP_SUDO="$(mktemp)"
trap 'rm -f "$TMP_SUDO"' EXIT
cat >"$TMP_SUDO" <<EOF
# Let the local dashboard change GPU power limits without a password.
# $HELPER validates the wattage against each card's real min/max; it is not a
# general-purpose command runner.
$TARGET_USER ALL=(root) NOPASSWD: $HELPER
EOF
visudo -cf "$TMP_SUDO" >/dev/null
install -m 0440 -o root -g root "$TMP_SUDO" "$SUDOERS"
rm -f "$TMP_SUDO"
trap - EXIT

echo "==> boot unit"
UNIT=/etc/systemd/system/nvidia-powercap.service
if [ -f "$UNIT" ] && ! grep -q 'nvidia-power apply-saved' "$UNIT"; then
  cp -a "$UNIT" "$UNIT.bak-$STAMP"
  echo "    backed up old unit to $UNIT.bak-$STAMP"
fi
cat >"$UNIT" <<EOF
[Unit]
Description=NVIDIA GPU power limits (persisted; controlled by the local dashboard)
Documentation=file://$SRC_DIR/../README.md
After=systemd-modules-load.service nvidia-persistenced.service
Wants=systemd-modules-load.service

[Service]
Type=oneshot
RemainAfterExit=yes
# Reads /etc/nvidia-power-limits.json and applies one limit per GPU UUID.
ExecStart=$HELPER apply-saved
TimeoutStartSec=30

[Install]
WantedBy=multi-user.target
EOF
chmod 0644 "$UNIT"

OLD=/etc/systemd/system/nvidia-powerlimit.service
if [ -f "$OLD" ]; then
  echo "==> retiring conflicting nvidia-powerlimit.service"
  systemctl disable --now nvidia-powerlimit.service 2>/dev/null || true
  mv "$OLD" "$OLD.disabled-$STAMP"
  echo "    moved to $OLD.disabled-$STAMP"
fi

systemctl daemon-reload
systemctl enable nvidia-powercap.service >/dev/null
systemctl restart nvidia-powercap.service

echo "==> verification"
nvidia-smi --query-gpu=index,name,power.limit,power.default_limit --format=csv
"$HELPER" show | sed -n '1,20p'

echo "==> dashboard"
if runuser -u "$TARGET_USER" -- env XDG_RUNTIME_DIR="/run/user/$TARGET_UID" \
     systemctl --user is-active --quiet "$DASHBOARD_UNIT.service" 2>/dev/null; then
  runuser -u "$TARGET_USER" -- env XDG_RUNTIME_DIR="/run/user/$TARGET_UID" \
    systemctl --user restart "$DASHBOARD_UNIT.service" && \
    echo "    restarted on http://127.0.0.1:${PORT:-8090}"
else
  echo "    dashboard is stopped; start it with: systemctl --user start $DASHBOARD_UNIT"
fi

echo
echo "Done. Set watts from the dashboard (GPU power row) or:"
echo "  sudo $HELPER set 0 120"
echo "  sudo $HELPER reset all"
