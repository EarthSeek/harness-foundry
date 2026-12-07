#!/usr/bin/env bash
# Strictly passive, zero-write, zero-credential-leak WSL2 AI Agent preflight audit.
set +e

redact_home() {
  sed "s|$HOME|/home/<user>|g; s|/mnt/c/Users/[^/:\t ]*|/mnt/c/Users/<user>|g"
}

echo "=== [1] Distro, Kernel, Memory & Disk ==="
DISTRO_STR="$(. /etc/os-release 2>/dev/null && printf '%s %s' "$ID" "$VERSION_ID")"
echo "  Distro: ${DISTRO_STR:-unknown} | Kernel: $(uname -r) | CPUs: $(nproc)"
free -m | awk '/Mem:/{m=$2; a=$7} /Swap:/{s=$2} END{printf "  Memory: Total=%sMB Avail=%sMB | Swap=%sMB\n", m, a, s}'
df -h / | awk 'NR==2{printf "  Root FS (/): Type/Dev=%s Size=%s Avail=%s Use=%s\n", $1, $2, $4, $5}'
echo "  CWD Filesystem: $(df -T . | awk 'NR==2{print $2}') ($(pwd | redact_home))"

echo "=== [2] /etc/wsl.conf, Systemd & PATH Interop Pollution ==="
echo "  PID 1: $(ps -p 1 -o comm= 2>/dev/null)"
if [ -f /etc/wsl.conf ]; then
  echo "  /etc/wsl.conf: $(tr '\n' ';' < /etc/wsl.conf)"
else
  echo "  /etc/wsl.conf: <missing>"
fi
TOT_PATH="$(printf '%s' "$PATH" | tr ':' '\n' | wc -l)"
MNT_PATH="$(printf '%s' "$PATH" | tr ':' '\n' | grep -c '^/mnt/' || true)"
echo "  PATH entries: total=${TOT_PATH}, PATH_MNT_WIN_ENTRIES=${MNT_PATH}"

echo "=== [3] Sandbox (bwrap/socat) & inotify Limits ==="
echo "  inotify.max_user_watches: $(cat /proc/sys/fs/inotify/max_user_watches 2>/dev/null || echo unknown)"
echo "  inotify.max_user_instances: $(cat /proc/sys/fs/inotify/max_user_instances 2>/dev/null || echo unknown)"
echo "  apparmor_restrict_unprivileged_userns: $(cat /proc/sys/kernel/apparmor_restrict_unprivileged_userns 2>/dev/null || echo na)"
if command -v bwrap >/dev/null 2>&1; then
  if bwrap --ro-bind / / --dev /dev --proc /proc /bin/true 2>/dev/null; then
    echo "  BWRAP_SMOKE: OK ($(bwrap --version 2>/dev/null))"
  else
    echo "  BWRAP_SMOKE: FAIL (check userns/AppArmor)"
  fi
else
  echo "  BWRAP_SMOKE: NOT_INSTALLED"
fi

echo "=== [4] Core CLI Tools & Cross-OS Binary Shadowing Check ==="
for t in rg fd fdfind uv git python3 node npm jq sqlite3 socat sccache codex claude dsh codebuddy; do
  p="$(command -v "$t" 2>/dev/null || true)"
  if [ -n "$p" ]; then
    shadow=""
    case "$p" in /mnt/*) shadow=" [WINDOWS_INTEROP_SHADOW]" ;; esac
    printf "  %-10s: %s%s\n" "$t" "$(printf '%s' "$p" | redact_home)" "$shadow"
  else
    printf "  %-10s: not_installed\n" "$t"
  fi
done

echo "=== [5] Whitelisted Configs & Git Hygiene (No Secrets) ==="
echo "  .ripgreprc exists: $([ -f "$HOME/.ripgreprc" ] && echo true || echo false)"
echo "  RIPGREP_CONFIG_PATH: $(printf '%s' "${RIPGREP_CONFIG_PATH:-unset}" | redact_home)"
echo "  PYTHONUTF8: ${PYTHONUTF8:-unset}"
echo "  git core.untrackedCache: $(git config --global --get core.untrackedCache 2>/dev/null || echo unset)"
echo "  git core.quotepath: $(git config --global --get core.quotepath 2>/dev/null || echo unset)"
echo "  ~/.agents/skills exists: $([ -d "$HOME/.agents/skills" ] && echo true || echo false)"
