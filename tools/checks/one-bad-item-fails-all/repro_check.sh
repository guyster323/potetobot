#!/usr/bin/env bash
# Recurrence type (PB-1 / PB-3 / PB-8): one unparseable or oversized item fails the whole operation.
# Usage: repro_check.sh [REPO]
#   A potetobot root contains both host/channel.c and host/peer_main.c (same rule as
#   dup_detect.py). Without REPO, the current directory is used if it is a potetobot
#   root; otherwise the repository that contains this script is checked (not the
#   current directory). The chosen path is physical (symlinks are resolved).
# Exit: 0 = type not present (fixed), 1 = type still present,
#       2 = ERROR: could not run, or a probe gave an unexpected result (never reported as PRESENT).

set -u
set -o pipefail

SCRIPT_DIR=$(cd -P "$(dirname "$0")" && pwd)
REPO=${1:-}

setup_error() {
  echo "FAIL setup: $*"
  echo "SUMMARY: ERROR, could not decide (exit 2)"
  exit 2
}
if [[ -z "$REPO" ]]; then
  if [[ -f host/peer_main.c && -f host/channel.c ]]; then
    REPO=$(pwd -P)
  elif [[ -f "$SCRIPT_DIR/../../../host/peer_main.c" && -f "$SCRIPT_DIR/../../../host/channel.c" ]]; then
    REPO=$(cd -P "$SCRIPT_DIR/../../.." && pwd)
  else
    setup_error "no repository found; usage: $0 /path/to/potetobot"
  fi
fi
REPO_ARG=$REPO
if ! REPO=$(cd -P "$REPO" 2>/dev/null && pwd); then
  setup_error "$REPO_ARG is not an existing directory"
fi

if [[ ! -f "$REPO/host/peer_main.c" || ! -f "$REPO/host/channel.c" ]]; then
  setup_error "$REPO does not look like potetobot (missing host/peer_main.c or host/channel.c)"
fi

WORKDIR=$(mktemp -d "${TMPDIR:-/tmp}/pb-type-repro.XXXXXX")
cleanup() { rm -rf "$WORKDIR"; }
trap cleanup EXIT

INC=(-I "$REPO/host" -I "$REPO/firmware/main")
CFLAGS=(-std=c11 -O0 -g)
failed=0

echo "== type: one-bad-item-fails-all"
echo "repo: $REPO"
echo

echo "-- PB-1 host/peer_main.c (long SAY line)"
PEER_SRC="$WORKDIR/peer_main.c"
if ! command -v python3 >/dev/null 2>&1; then
  setup_error "python3: command not found"
fi
if ! python3 "$SCRIPT_DIR/patch_peer.py" "$REPO/host/peer_main.c" "$PEER_SRC" >"$WORKDIR/patch_peer.txt" 2>&1; then
  echo "FAIL setup: could not stub grok_bot_is_driving"
  cat "$WORKDIR/patch_peer.txt" >&2
  echo "SUMMARY: ERROR, could not decide (exit 2)"
  exit 2
fi

PEER_BIN="$WORKDIR/peer"
if ! gcc "${CFLAGS[@]}" "${INC[@]}" -o "$PEER_BIN" \
    "$PEER_SRC" \
    "$REPO/firmware/main/say.c" \
    "$REPO/firmware/main/schedule.c" \
    "$REPO/firmware/main/frame_table.c" >"$WORKDIR/peer_build.txt" 2>&1; then
  echo "FAIL setup: peer_main did not compile"
  cat "$WORKDIR/peer_build.txt" >&2
  echo "SUMMARY: ERROR, could not decide (exit 2)"
  exit 2
fi

python3 "$SCRIPT_DIR/make_say_inputs.py" "$WORKDIR"

run_peer() {
  local input=$1
  local out=$2
  local err=$3
  local rcfile=$4
  set +e
  POTETOBOT_DRIVER=grok-bot "$PEER_BIN" <"$input" >"$out" 2>"$err"
  echo $? >"$rcfile"
  set -e
}

run_peer "$WORKDIR/say_165.txt" "$WORKDIR/s165.out" "$WORKDIR/s165.err" "$WORKDIR/s165.rc"
run_peer "$WORKDIR/say_166.txt" "$WORKDIR/s166.out" "$WORKDIR/s166.err" "$WORKDIR/s166.rc"
rc165=$(cat "$WORKDIR/s165.rc")
rc166=$(cat "$WORKDIR/s166.rc")
echo "  165 Hangul chars: exit $rc165  stdout=$(tr '\n' '|' < "$WORKDIR/s165.out")"
echo "  166 Hangul chars: exit $rc166  stderr=$(tr '\n' '|' < "$WORKDIR/s166.err")  stdout=$(tr '\n' '|' < "$WORKDIR/s166.out")"

if [[ "$rc165" == "0" && "$rc166" == "3" ]] && grep -q "rejected line" "$WORKDIR/s166.err" \
    && ! grep -q "poteto speaking" "$WORKDIR/s166.out"; then
  echo "  RESULT: PRESENT (PB-1 still reproduces)"
  failed=1
elif [[ "$rc165" == "0" && "$rc166" == "0" ]] && grep -q "speaking" "$WORKDIR/s166.out"; then
  echo "  RESULT: ABSENT (long SAY no longer kills the peer)"
else
  echo "  RESULT: ERROR (unexpected PB-1 result: rc165=$rc165 rc166=$rc166; the check itself is not trustworthy)"
  echo "SUMMARY: ERROR, could not decide (exit 2)"
  exit 2
fi
echo

echo "-- PB-3 host/channel.c poteto_channel_match (one bad sibling row)"
CHAN_BIN="$WORKDIR/probe_channel"
if ! gcc "${CFLAGS[@]}" "${INC[@]}" -o "$CHAN_BIN" \
    "$SCRIPT_DIR/probe_channel.c" "$REPO/host/channel.c" "$SCRIPT_DIR/dest_stub.c" \
    >"$WORKDIR/chan_build.txt" 2>&1; then
  echo "FAIL setup: channel probe did not compile"
  cat "$WORKDIR/chan_build.txt" >&2
  echo "SUMMARY: ERROR, could not decide (exit 2)"
  exit 2
fi

set +e
"$CHAN_BIN" >"$WORKDIR/chan.out" 2>"$WORKDIR/chan.err"
chan_rc=$?
set -e
cat "$WORKDIR/chan.out"
if [[ -s "$WORKDIR/chan.err" ]]; then
  cat "$WORKDIR/chan.err" >&2
fi
if [[ "$chan_rc" == "0" ]]; then
  echo "  RESULT: ABSENT (a bad sibling row no longer fails the whole match)"
elif [[ "$chan_rc" == "1" ]]; then
  echo "  RESULT: PRESENT (PB-3 still reproduces)"
  failed=1
else
  echo "  RESULT: ERROR (PB-3 probe returned exit $chan_rc; the check itself is not trustworthy)"
  echo "SUMMARY: ERROR, could not decide (exit 2)"
  exit 2
fi
echo

echo "-- PB-8 host/channel.c fill_chat / collect_open_chats (one bad chat title fails the whole list)"
FILL_BIN="$WORKDIR/probe_fill_chat"
# fill_chat and collect_open_chats are static and live in the _WIN32 branch of channel.c.
# The probe #includes channel.c and compiles it with -D_WIN32 against win_stub/windows.h (Linux only).
if ! gcc "${CFLAGS[@]}" -D_WIN32 -ffunction-sections -fdata-sections -Wl,--gc-sections \
    -I "$SCRIPT_DIR/win_stub" -I "$REPO/host" -o "$FILL_BIN" \
    "$SCRIPT_DIR/probe_fill_chat.c" >"$WORKDIR/fill_build.txt" 2>&1; then
  echo "FAIL setup: fill_chat probe did not compile"
  cat "$WORKDIR/fill_build.txt" >&2
  echo "SUMMARY: ERROR, could not decide (exit 2)"
  exit 2
fi

set +e
"$FILL_BIN" >"$WORKDIR/fill.out" 2>"$WORKDIR/fill.err"
fill_rc=$?
set -e
cat "$WORKDIR/fill.out"
if [[ -s "$WORKDIR/fill.err" ]]; then
  cat "$WORKDIR/fill.err" >&2
fi
if [[ "$fill_rc" == "0" ]]; then
  echo "  RESULT: ABSENT (a null or oversized title no longer fails the whole chat list)"
elif [[ "$fill_rc" == "1" ]]; then
  echo "  RESULT: PRESENT (PB-8 still reproduces)"
  failed=1
else
  echo "  RESULT: ERROR (PB-8 probe returned exit $fill_rc; the check itself is not trustworthy)"
  echo "SUMMARY: ERROR, could not decide (exit 2)"
  exit 2
fi
echo

if [[ "$failed" -ne 0 ]]; then
  echo "SUMMARY: bug type is still present"
  exit 1
fi
echo "SUMMARY: bug type was not reproduced"
exit 0
