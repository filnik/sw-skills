#!/bin/bash
# sub-codex.sh --send resumes a finished run without waiting on the caller's stdin. Fake codex, throwaway home; the
# caller's stdin is a fifo that never closes. Run: bash tests/test_sub_codex_stdin.sh (exit 0 = green).
here=$(cd "$(dirname "$0")/../skills/sub-codex/scripts" && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/sub-codex-stdin.XXXXXX") || exit 1
pid=""
trap 'exec 3<&-; [ -n "$pid" ] && { pkill -P "$pid" 2>/dev/null; kill "$pid" 2>/dev/null; }; rm -rf "$tmp"' EXIT
mkdir -p "$tmp/home/.codex" "$tmp/work" "$tmp/out"
export HOME="$tmp/home" TMPDIR="$tmp/out" SUB_CODEX_ROUTE="codex normal" SUB_CODEX_BIN="$tmp/codex" FAKE="$tmp"
unset ITERM_SESSION_ID

# like the real codex, a resume with a prompt argument waits for its stdin to close (here at most 15 s)
cat > "$tmp/codex" <<'FAKE_CODEX'
#!/bin/bash
[ "$2" = resume ] && resume=yes || resume=no
while [ $# -gt 0 ]; do case $1 in -o) o=$2; shift 2 ;; *) shift ;; esac; done
echo "session id: fake-session-1"
if [ "$resume" = yes ]; then
  if read -r -t 15 _; then echo "stdin: data" > "$FAKE/stdin"; else echo "stdin: closed or timed out" > "$FAKE/stdin"; fi
  echo "final: resumed" > "$o"
  exit 0
fi
cat > /dev/null
echo "final: first" > "$o"
FAKE_CODEX
chmod +x "$tmp/codex"

bash "$here/sub-codex.sh" --cd "$tmp/work" --name stdin "do the task" > /dev/null || { echo "FAIL first run"; exit 1; }

mkfifo "$tmp/fifo"; exec 3<>"$tmp/fifo"
bash "$here/sub-codex.sh" --send stdin "one more thing" <&3 > "$tmp/send.out" 2>&1 & pid=$!
for _ in $(seq 100); do kill -0 "$pid" 2>/dev/null || break; sleep 0.05; done
if kill -0 "$pid" 2>/dev/null; then
  echo "FAIL --send still waiting on the caller's stdin after 5 s"; exit 1
fi
if grep -q '^final: resumed$' "$tmp/send.out" && [ "$(cat "$tmp/stdin" 2>/dev/null)" = "stdin: closed or timed out" ]; then
  echo "ok   --send resumes a finished run with the caller's stdin left open"
else
  echo "FAIL --send output:"; cat "$tmp/send.out"; exit 1
fi
