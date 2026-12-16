#!/usr/bin/env bash
# Development loop: build the .deb, remove the installed Suvai Agent, install the new package.
#
#   dev/debug.sh                 build  ->  sudo apt remove suvai  ->  sudo apt install dist/suvai_<VERSION>_amd64.deb
#   dev/debug.sh --skip-build    reinstall the .deb already in dist/ (no rebuild)
#   dev/debug.sh --keep-data     keep ~/.suvai, settings and history through the removal (see below)
#   dev/debug.sh --no-launch     do not start Suvai Agent at the end (by default it is opened, detached from this terminal)
#   dev/debug.sh --dry-run       print what would run; change nothing
#
# WARNING: `apt remove suvai` deletes Suvai Agent's data in every user's home (settings, history, logs); only downloaded models are kept.
# That is the package's designed behaviour. --keep-data sets the package's own marker (~/.suvai/keep-data) for the duration of this run
# and takes it away again afterwards (a marker you created yourself earlier is never removed).
# Exit codes: 0 done, 1 a step failed, 2 bad usage.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

usage() { sed -n '2,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
BUILD=1; KEEP=0; DRY=0; LAUNCH=1
for a in "$@"; do
  case "$a" in
    --skip-build) BUILD=0 ;;
    --keep-data) KEEP=1 ;;
    --no-launch) LAUNCH=0 ;;
    -n|--dry-run) DRY=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $a" >&2; usage >&2; exit 2 ;;
  esac
done

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then B=$'\e[1m'; R=$'\e[31m'; G=$'\e[32m'; Y=$'\e[33m'; Z=$'\e[0m'; else B=""; R=""; G=""; Y=""; Z=""; fi
step() { STEP="$*"; printf '\n%s==> %s%s\n' "$B" "$*" "$Z"; }
warn() { printf '%s!%s %s\n' "$Y" "$Z" "$*" >&2; }
die()  { printf '%serror:%s %s\n' "$R" "$Z" "$1" >&2; exit "${2:-1}"; }
run()  { if [ "$DRY" = 1 ]; then printf '  [dry-run] %s\n' "$*"; else "$@"; fi; }

STEP="starting"
MARKER="$HOME/.suvai/keep-data"; MADE_MARKER=0
cleanup() {
  if [ "$MADE_MARKER" = 1 ]; then rm -f "$MARKER"; rmdir "$HOME/.suvai" 2>/dev/null || true; fi
}
trap 'rc=$?; printf "%serror:%s step failed: %s (dev/debug.sh line %s, exit %s)\n" "$R" "$Z" "$STEP" "$LINENO" "$rc" >&2; exit "$rc"' ERR
trap cleanup EXIT
trap 'echo "interrupted" >&2; exit 130' INT TERM

[ "$(id -u)" -ne 0 ] || die "run this as your normal user (it uses sudo only for apt); as root the build would leave root-owned files in the repository" 2
for t in sudo apt-get dpkg python3; do command -v "$t" >/dev/null || die "missing tool: $t"; done
[ -f VERSION ] && [ -x packaging/build-deb.sh ] || die "run from the Suvai repository ($ROOT does not look like it)" 2

VERSION="$(tr -d '[:space:]' < VERSION)"
DEB="$ROOT/dist/suvai_${VERSION}_amd64.deb"

# Ask for the sudo password now, not after a long build.
if [ "$DRY" != 1 ]; then step "sudo access"; sudo -v || die "could not get sudo access"; fi

# 1. build
if [ "$BUILD" = 1 ]; then
  step "building the package (packaging/build-deb.sh)"
  run "$ROOT/packaging/build-deb.sh"
else
  step "skipping the build (--skip-build)"
fi

# 2. the package must be there, and be the version we think it is
step "checking $DEB"
if [ "$DRY" != 1 ]; then
  [ -f "$DEB" ] || die "$DEB not found. Build it first (run without --skip-build) or check dist/."
  built="$(dpkg-deb -f "$DEB" Version)" || die "$DEB is not a valid .deb"
  [ "$built" = "$VERSION" ] || die "the package says version $built but VERSION is $VERSION: rebuild (run without --skip-build)"
  if [ -f "$DEB.sha256" ]; then (cd "$ROOT/dist" && sha256sum -c --status "$(basename "$DEB").sha256") || die "checksum mismatch for $DEB: rebuild it"; fi
  echo "  ok: suvai $built"
fi

# 3. keep the user's data through the removal (optional)
if [ "$KEEP" = 1 ]; then
  step "keeping your Suvai Agent data through the removal (--keep-data)"
  if [ -e "$MARKER" ]; then echo "  $MARKER already exists: left as it is"
  elif [ "$DRY" = 1 ]; then echo "  [dry-run] touch $MARKER"
  else mkdir -p "$HOME/.suvai" && : > "$MARKER" && MADE_MARKER=1 && echo "  created $MARKER (removed again at the end)"; fi
else
  warn "apt remove deletes Suvai Agent's settings and history in your home (use --keep-data to keep them)"
fi

# 4. remove the installed one (a first install has nothing to remove)
if dpkg -s suvai >/dev/null 2>&1; then
  step "removing the installed suvai ($(dpkg-query -W -f='${Version}' suvai 2>/dev/null || echo '?'))"
  run sudo apt-get remove -y suvai
else
  step "suvai is not installed: nothing to remove"
fi

# 5. install the new one
step "installing $DEB"
run sudo apt-get install -y "$DEB"

# 6. confirm
if [ "$DRY" != 1 ]; then
  step "checking the installation"
  have="$(dpkg-query -W -f='${Version}' suvai 2>/dev/null || true)"
  [ "$have" = "$VERSION" ] || die "suvai $VERSION was not installed (dpkg reports '${have:-nothing}')"
  command -v suvai >/dev/null || die "suvai $have is installed but the suvai command was not found on your PATH (open a new terminal, or run /usr/bin/suvai)"
  printf '%s✓%s suvai %s installed.\n' "$G" "$Z" "$have"
fi

# 7. open it (detached: it keeps running when this terminal closes)
if [ "$LAUNCH" = 1 ]; then
  step "opening Suvai Agent"
  if [ "$DRY" = 1 ]; then
    echo "  [dry-run] suvai (detached)"
  elif [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
    warn "no graphical display here (DISPLAY/WAYLAND_DISPLAY unset), so the window cannot open. In a terminal use: suvai --cli"
  else
    if command -v setsid >/dev/null; then setsid -f suvai >/dev/null 2>&1 </dev/null; else nohup suvai >/dev/null 2>&1 </dev/null & fi
    echo "  started: suvai   (terminal UI instead: suvai --cli)"
  fi
fi
[ "$DRY" != 1 ] || printf '\n%sDry run finished.%s\n' "$B" "$Z"
