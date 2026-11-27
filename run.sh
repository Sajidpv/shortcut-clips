#!/usr/bin/env bash
# Shortcut Clips: one command to set up and run everything.
#   ./run.sh              set up (first time only), then start the app and open it in your browser
#   ./run.sh --help       all options
# Safe to re-run any time: finished steps are skipped.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$ROOT"

PORT_WEB=3000
PORT_WORKER=8787
MODE=prod
YES=0
OPEN=1
UPDATE=0
ACTION=run

RUN_DIR="$ROOT/data/run"
LOG_DIR="$ROOT/data/logs"
VENV="$ROOT/.venv"

# ---------------------------------------------------------------- output helpers
if [ -t 1 ]; then
  C_OK=$'\033[32m'; C_BAD=$'\033[31m'; C_WARN=$'\033[33m'; C_DIM=$'\033[2m'; C_B=$'\033[1m'; C_OFF=$'\033[0m'
else
  C_OK=""; C_BAD=""; C_WARN=""; C_DIM=""; C_B=""; C_OFF=""
fi
step() { printf '\n%s%s%s\n' "$C_B" "$*" "$C_OFF"; }
ok()   { printf '  %s✓%s %s\n' "$C_OK" "$C_OFF" "$*"; }
note() { printf '  %s%s%s\n' "$C_DIM" "$*" "$C_OFF"; }
warn() { printf '  %s!%s %s\n' "$C_WARN" "$C_OFF" "$*"; }
fail() { # fail "what went wrong" "one-line fix"
  printf '  %s✗ %s%s\n' "$C_BAD" "$1" "$C_OFF" >&2
  [ -n "${2:-}" ] && printf '    fix: %s\n' "$2" >&2
  exit 1
}

usage() {
  cat <<EOF
Shortcut Clips: set up and run the whole app with one command.

Usage: ./run.sh [options]

  (no options)        set up what is missing, start the app, open http://localhost:$PORT_WEB
  --yes, -y           answer "yes" to every question (install missing tools, stop old instances)
  --dev               run the web app with 'next dev' (hot reload) instead of a production build
  --no-open           don't open the browser
  --port-web N        web port (default 3000)
  --port-worker N     worker/API port (default 8787)
  --update            git pull, then refresh Python and Node dependencies
  --stop              stop a running instance and exit
  --status            show what is running and exit
  --help, -h          this text

Logs: data/logs/worker.log and data/logs/web.log      Data: data/ (database, videos, exports)
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --yes|-y) YES=1 ;;
    --dev) MODE=dev ;;
    --no-open) OPEN=0 ;;
    --port-web) PORT_WEB="${2:-}"; shift ;;
    --port-worker) PORT_WORKER="${2:-}"; shift ;;
    --update) UPDATE=1 ;;
    --stop) ACTION=stop ;;
    --status) ACTION=status ;;
    --help|-h) usage; exit 0 ;;
    *) printf 'Unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done
case "$PORT_WEB$PORT_WORKER" in *[!0-9]*|"") fail "Ports must be numbers." "./run.sh --port-web 3000 --port-worker 8787" ;; esac
[ "$PORT_WEB" -ne "$PORT_WORKER" ] || fail "The web and worker ports must differ." "pick two different numbers"

mkdir -p "$RUN_DIR" "$LOG_DIR"

ask() { # ask "question"  -> 0 for yes
  [ "$YES" -eq 1 ] && { note "$1 yes (--yes)"; return 0; }
  if [ -r /dev/tty ] && [ -t 0 ]; then
    local a; printf '  ? %s [y/N] ' "$1" >&2; read -r a || a=""
    case "$a" in y|Y|yes|YES) return 0 ;; esac
  fi
  return 1
}

# ---------------------------------------------------------------- process helpers
port_pid() { lsof -nP -iTCP:"$1" -sTCP:LISTEN -t 2>/dev/null | head -1 || true; }

is_ours() { # does this pid belong to this checkout?
  local pid="$1" cmd cwd
  cmd="$(ps -o command= -p "$pid" 2>/dev/null || true)"
  case "$cmd" in *"$ROOT"*) return 0 ;; esac
  cwd="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -1 || true)"
  case "$cwd" in "$ROOT"|"$ROOT"/*) return 0 ;; esac
  return 1
}

kill_tree() { # TERM, wait up to 6 s, then KILL; includes children
  local pid="$1" kids i
  kids="$(pgrep -P "$pid" 2>/dev/null || true)"
  kill "$pid" 2>/dev/null || true
  for k in $kids; do kill_tree "$k"; done
  for i in 1 2 3 4 5 6 7 8 9 10 11 12; do kill -0 "$pid" 2>/dev/null || return 0; sleep 0.5; done
  kill -9 "$pid" 2>/dev/null || true
}

pidfile_pid() { [ -f "$RUN_DIR/$1.pid" ] && cat "$RUN_DIR/$1.pid" || true; }

stop_ours() { # stop everything of ours (pid files + ports); prints what it did
  local n=0 name pid p rp
  rp="$(pidfile_pid run)"
  if [ -n "$rp" ] && [ "$rp" != "$$" ] && kill -0 "$rp" 2>/dev/null && is_ours "$rp"; then
    kill -TERM "$rp" 2>/dev/null || true
    for p in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do kill -0 "$rp" 2>/dev/null || break; sleep 0.5; done
    n=$((n + 1)); ok "stopped the running ./run.sh (pid $rp)"
  fi
  rm -f "$RUN_DIR/run.pid"
  for name in web worker; do
    pid="$(pidfile_pid "$name")"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && is_ours "$pid"; then
      kill_tree "$pid"; n=$((n + 1)); ok "stopped $name (pid $pid)"
    fi
    rm -f "$RUN_DIR/$name.pid"
  done
  for p in "$PORT_WEB" "$PORT_WORKER"; do
    pid="$(port_pid "$p")"
    if [ -n "$pid" ] && is_ours "$pid"; then kill_tree "$pid"; n=$((n + 1)); ok "stopped process $pid on port $p"; fi
  done
  [ "$n" -gt 0 ] || note "nothing of ours was running on ports $PORT_WEB / $PORT_WORKER"
}

# ---------------------------------------------------------------- --status / --stop
if [ "$ACTION" = status ]; then
  step "Shortcut Clips status"
  for pair in "worker:$PORT_WORKER" "web:$PORT_WEB"; do
    name="${pair%%:*}"; port="${pair##*:}"; pid="$(port_pid "$port")"
    if [ -z "$pid" ]; then printf '  %s○%s %-7s not running (port %s free)\n' "$C_DIM" "$C_OFF" "$name" "$port"
    elif is_ours "$pid"; then printf '  %s●%s %-7s running, pid %s, port %s\n' "$C_OK" "$C_OFF" "$name" "$pid" "$port"
    else printf '  %s!%s %-7s port %s is used by another program (pid %s: %s)\n' "$C_WARN" "$C_OFF" "$name" "$port" "$pid" "$(ps -o comm= -p "$pid" 2>/dev/null || echo "?")"; fi
  done
  if h="$(curl -fsS -m 3 "http://127.0.0.1:$PORT_WORKER/health" 2>/dev/null)"; then
    printf '  worker health: %s\n' "$(printf '%s' "$h" | head -c 160)"
  fi
  printf '  web:    http://localhost:%s\n  worker: http://127.0.0.1:%s/docs\n  logs:   %s/{worker,web}.log\n' "$PORT_WEB" "$PORT_WORKER" "data/logs"
  exit 0
fi
if [ "$ACTION" = stop ]; then
  step "Stopping Shortcut Clips"
  stop_ours
  exit 0
fi

# ---------------------------------------------------------------- 1. system checks
step "1/7  Checking your Mac"
OS="$(uname -s)"; ARCH="$(uname -m)"
if [ "$OS" = Darwin ] && [ "$ARCH" = arm64 ]; then ok "macOS on Apple Silicon (fast GPU transcription available)"
elif [ "$OS" = Darwin ]; then warn "Intel Mac detected: everything works, but transcription runs on the CPU and is slower."
else warn "$OS detected: this app is built for macOS; continuing, but some steps may need manual work."; fi

have_brew=0; command -v brew >/dev/null 2>&1 && have_brew=1

need_brew() { # need_brew <formula> <what>
  if [ "$have_brew" -eq 0 ]; then
    printf '  %s✗ %s is missing and Homebrew (the Mac package manager) is not installed.%s\n' "$C_BAD" "$2" "$C_OFF" >&2
    printf '    fix: install Homebrew first, then run ./run.sh again:\n' >&2
    printf '    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"\n' >&2
    exit 1
  fi
  if ask "Install $2 with Homebrew (brew install $1)?"; then
    brew install "$1" || fail "brew install $1 failed." "run 'brew doctor', fix what it reports, then ./run.sh"
  else
    fail "$2 is required." "brew install $1"
  fi
}

if [ "$have_brew" -eq 1 ]; then ok "Homebrew"; else note "Homebrew not found (only needed if something below is missing)"; fi

# ffmpeg
if command -v ffmpeg >/dev/null 2>&1; then :; else need_brew ffmpeg "ffmpeg"; fi
command -v ffmpeg >/dev/null 2>&1 || fail "ffmpeg still not found after install." "brew link ffmpeg"
FFV="$(ffmpeg -version 2>/dev/null | head -1 | awk '{print $3}')"
ffmpeg -hide_banner -encoders 2>/dev/null | grep -q libx264 || fail "ffmpeg has no H.264 encoder (libx264)." "brew reinstall ffmpeg"
ok "ffmpeg $FFV"

# python >= 3.11
PYBIN=""
py_ok() { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; }
find_python() {
  local c
  for c in python3.13 python3.12 python3.11 python3 python; do
    if command -v "$c" >/dev/null 2>&1 && py_ok "$c"; then PYBIN="$(command -v "$c")"; return 0; fi
  done
  return 1
}
if [ -x "$VENV/bin/python" ] && py_ok "$VENV/bin/python"; then
  PYBIN="$VENV/bin/python"
elif ! find_python; then
  need_brew python@3.13 "Python 3.11 or newer"
  find_python || fail "Python 3.11+ still not found after install." "open a new Terminal window and run ./run.sh again"
fi
ok "Python $("$PYBIN" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])')"

# node >= 20
node_major() { node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0; }
if ! command -v node >/dev/null 2>&1 || [ "$(node_major)" -lt 20 ]; then
  need_brew node "Node.js 20 or newer"
  hash -r
  [ "$(node_major)" -ge 20 ] || fail "Node.js 20+ not found after install." "open a new Terminal window and run ./run.sh again"
fi
ok "Node $(node --version)"
command -v npm >/dev/null 2>&1 || fail "npm is missing." "brew reinstall node"

# ---------------------------------------------------------------- optional update
if [ "$UPDATE" -eq 1 ]; then
  step "Updating"
  if [ -d .git ]; then git pull --ff-only && ok "code updated" || fail "git pull failed (local changes?)." "git status, then commit or stash your changes"; else warn "not a git checkout, skipping git pull"; fi
  rm -f "$VENV/.requirements.stamp" web/node_modules/.sc-lock-stamp
fi

# ---------------------------------------------------------------- 2. python env
step "2/7  Python environment"
SETUP_LOG="$LOG_DIR/setup.log"
: >> "$SETUP_LOG"
if [ ! -x "$VENV/bin/python" ]; then
  note "creating .venv ..."
  "$PYBIN" -m venv "$VENV" >>"$SETUP_LOG" 2>&1 || fail "could not create .venv." "rm -rf .venv && ./run.sh   (details: data/logs/setup.log)"
fi
PYV="$("$VENV/bin/python" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
REQ_STAMP="$(shasum worker/requirements.txt | awk '{print $1}')-$PYV-$ARCH"
if [ "$(cat "$VENV/.requirements.stamp" 2>/dev/null || true)" = "$REQ_STAMP" ]; then
  ok "dependencies up to date"
else
  note "installing Python packages (first run takes 1-3 minutes) ..."
  "$VENV/bin/python" -m pip install -q --upgrade pip >>"$SETUP_LOG" 2>&1 || true
  "$VENV/bin/python" -m pip install -q -r worker/requirements.txt >>"$SETUP_LOG" 2>&1 \
    || fail "pip could not install the Python packages." "check your internet connection, then ./run.sh   (details: data/logs/setup.log)"
  if [ "$OS" = Darwin ] && [ "$ARCH" = arm64 ]; then
    "$VENV/bin/python" -m pip install -q --no-deps mlx-whisper==0.4.3 >>"$SETUP_LOG" 2>&1 \
      || warn "mlx-whisper (GPU transcription) could not be installed; the CPU engine will be used."
  fi
  printf '%s' "$REQ_STAMP" > "$VENV/.requirements.stamp"
  ok "Python packages installed"
fi

# ---------------------------------------------------------------- 3. node deps
step "3/7  Web app dependencies"
[ -f web/package-lock.json ] || fail "web/package-lock.json is missing." "git checkout web/package-lock.json"
LOCK_STAMP="$(shasum web/package-lock.json | awk '{print $1}')"
if [ -d web/node_modules ] && [ "$(cat web/node_modules/.sc-lock-stamp 2>/dev/null || true)" = "$LOCK_STAMP" ]; then
  ok "node_modules up to date"
else
  note "npm ci (first run takes about a minute) ..."
  (cd web && npm ci --no-audit --no-fund >>"$SETUP_LOG" 2>&1) \
    || fail "npm ci failed." "check your internet connection, then ./run.sh   (details: data/logs/setup.log)"
  printf '%s' "$LOCK_STAMP" > web/node_modules/.sc-lock-stamp
  rm -rf "$ROOT/web/.next/dev"   # a stale dev cache points at the old node_modules
  ok "node_modules installed"
fi

# ---------------------------------------------------------------- 4. env file
step "4/7  Settings file"
if [ -f .env ]; then ok ".env exists (left untouched)"
else cp .env.example .env && ok "created .env from .env.example (add API keys later in Settings, or here)"; fi

# ---------------------------------------------------------------- 5. models
step "5/7  AI models"
if (cd "$ROOT" && "$VENV/bin/python" -m worker.fetch_models --check) >/dev/null 2>&1; then
  ok "speech and face models present"
else
  note "first run: downloading the speech model (about 0.5 GB, once). Progress below."
  (cd "$ROOT" && "$VENV/bin/python" -m worker.fetch_models) 2>&1 | tee -a "$SETUP_LOG" || true
  (cd "$ROOT" && "$VENV/bin/python" -m worker.fetch_models --check) >/dev/null 2>&1 \
    || warn "model download didn't finish; the app will fetch it on first use (see the Setup page)."
  ok "models step done"
fi

# ---------------------------------------------------------------- 6. ports + build
step "6/7  Starting"
for pair in "worker:$PORT_WORKER" "web:$PORT_WEB"; do
  name="${pair%%:*}"; port="${pair##*:}"; pid="$(port_pid "$port")"
  [ -n "$pid" ] || continue
  if is_ours "$pid"; then
    if ask "Port $port is used by an earlier Shortcut Clips $name (pid $pid). Stop it and restart?"; then
      kill_tree "$pid"; ok "stopped old $name"
    else
      fail "port $port is busy with an earlier instance." "./run.sh --stop   (or ./run.sh --yes to restart it)"
    fi
  else
    fail "port $port is used by another program (pid $pid: $(ps -o comm= -p "$pid" 2>/dev/null || echo "?"))." \
         "free it, or choose other ports: ./run.sh --port-web 3100 --port-worker 8797"
  fi
done
rm -f "$RUN_DIR/web.pid" "$RUN_DIR/worker.pid"

export WORKER_URL="http://127.0.0.1:$PORT_WORKER"
export NEXT_TELEMETRY_DISABLED=1

if [ "$MODE" = prod ]; then
  BUILD_STAMP_FILE="web/.next/.sc-build-stamp"
  SRC_HASH="$( (cd web && find app components lib public next.config.ts package.json package-lock.json tsconfig.json postcss.config.* \
      -type f 2>/dev/null | LC_ALL=C sort | xargs shasum 2>/dev/null; printf '%s' "$WORKER_URL") | shasum | awk '{print $1}')"
  if [ -f web/.next/BUILD_ID ] && [ "$(cat "$BUILD_STAMP_FILE" 2>/dev/null || true)" = "$SRC_HASH" ]; then
    ok "web build is current (cached)"
  else
    note "building the web app (about a minute, only when the code changes) ..."
    (cd web && npm run build >"$LOG_DIR/web-build.log" 2>&1) \
      || { tail -n 15 "$LOG_DIR/web-build.log" >&2; fail "the web build failed." "see data/logs/web-build.log (or try ./run.sh --dev)"; }
    printf '%s' "$SRC_HASH" > "$BUILD_STAMP_FILE"
    ok "web app built"
  fi
fi

CHILDREN=()
CLEANED=0
cleanup() {
  [ "$CLEANED" -eq 0 ] || return 0
  CLEANED=1
  printf '\n%sStopping Shortcut Clips ...%s\n' "$C_B" "$C_OFF"
  local p
  for p in ${CHILDREN[@]+"${CHILDREN[@]}"}; do kill_tree "$p"; done
  rm -f "$RUN_DIR/web.pid" "$RUN_DIR/worker.pid" "$RUN_DIR/run.pid"
  printf '  stopped. Your projects are kept in data/.\n'
}
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM
trap cleanup EXIT
echo "$$" > "$RUN_DIR/run.pid"

( cd "$ROOT" && exec "$VENV/bin/python" -m uvicorn worker.main:app --host 127.0.0.1 --port "$PORT_WORKER" ) >>"$LOG_DIR/worker.log" 2>&1 &
WPID=$!; CHILDREN+=("$WPID"); echo "$WPID" > "$RUN_DIR/worker.pid"
if [ "$MODE" = prod ]; then
  ( cd web && exec ./node_modules/.bin/next start -p "$PORT_WEB" ) >>"$LOG_DIR/web.log" 2>&1 &
else
  ( cd web && exec ./node_modules/.bin/next dev -p "$PORT_WEB" ) >>"$LOG_DIR/web.log" 2>&1 &
fi
XPID=$!; CHILDREN+=("$XPID"); echo "$XPID" > "$RUN_DIR/web.pid"

wait_for() { # wait_for <url> <seconds> <pid> <name>
  local i n="$2"
  for ((i = 0; i < n; i++)); do
    curl -fsS -m 2 "$1" >/dev/null 2>&1 && return 0
    kill -0 "$3" 2>/dev/null || { tail -n 15 "$LOG_DIR/$4.log" >&2; fail "the $4 stopped while starting." "see data/logs/$4.log"; }
    sleep 1
  done
  return 1
}
wait_for "http://127.0.0.1:$PORT_WORKER/health" 90 "$WPID" worker \
  || fail "the worker didn't answer on port $PORT_WORKER." "see data/logs/worker.log"
ok "worker is up      http://127.0.0.1:$PORT_WORKER"
wait_for "http://localhost:$PORT_WEB/" 180 "$XPID" web \
  || fail "the web app didn't answer on port $PORT_WEB." "see data/logs/web.log"
ok "web app is up     http://localhost:$PORT_WEB"
curl -fsS -m 5 "http://localhost:$PORT_WEB/api/health" >/dev/null 2>&1 \
  && ok "web -> worker connection works" \
  || warn "the web app can't reach the worker yet (check data/logs/web.log)"

# ---------------------------------------------------------------- 7. open + wait
step "7/7  Ready"
printf '  %sOpen http://localhost:%s%s\n' "$C_B" "$PORT_WEB" "$C_OFF"
printf '  Logs:  tail -f data/logs/worker.log data/logs/web.log\n  Stop:  press Ctrl-C here (or ./run.sh --stop from another window)\n'
if [ "$OPEN" -eq 1 ]; then
  if command -v open >/dev/null 2>&1; then open "http://localhost:$PORT_WEB" >/dev/null 2>&1 || true
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "http://localhost:$PORT_WEB" >/dev/null 2>&1 || true; fi
fi

while kill -0 "$WPID" 2>/dev/null && kill -0 "$XPID" 2>/dev/null; do sleep 2; done
if ! kill -0 "$WPID" 2>/dev/null; then tail -n 15 "$LOG_DIR/worker.log" >&2; fail "the worker stopped unexpectedly." "see data/logs/worker.log, then ./run.sh"; fi
tail -n 15 "$LOG_DIR/web.log" >&2; fail "the web app stopped unexpectedly." "see data/logs/web.log, then ./run.sh"
