#!/bin/bash
# Checks messages to sub-codex runs (--send, --inbox, the resume at the end of a run) on a throwaway home, with a fake
# codex (SUB_CODEX_BIN) that records the prompts it gets. Never starts Codex.
here=$(cd "$(dirname "$0")" && pwd); fail=0
tmp=$(mktemp -d "${TMPDIR:-/tmp}/sub-codex-send.XXXXXX") || exit 1
trap 'touch "$tmp"/go-*; wait; rm -rf "$tmp"' EXIT
check() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected $3, got $2"; fail=1; fi; }
mkdir -p "$tmp/home/.codex" "$tmp/work" "$tmp/out"
export HOME="$tmp/home" TMPDIR="$tmp/out" SUB_CODEX_ROUTE="codex normal" SUB_CODEX_BIN="$tmp/codex" FAKE="$tmp"
unset ITERM_SESSION_ID
out="$tmp/out/sub-codex"

# the fake codex: "exec … -o FILE -" (prompt on stdin) or "exec resume ID … -o FILE PROMPT". FAKE_MODE wait: waits
# for FAKE_GO before it ends; late: reads the inbox with the preamble's command first, then waits.
cat > "$tmp/codex" <<'EOF'
#!/bin/bash
[ "$2" = resume ] && resume=yes || resume=no
while [ $# -gt 0 ]; do case $1 in -o) o=$2; shift 2 ;; *) last=$1; shift ;; esac; done
echo "session id: fake-session-1"
if [ "$resume" = yes ]; then
  printf '%s\n=====\n' "$last" >> "$FAKE/resumes"
  echo "final: resumed" > "$o"
  exit 0
fi
prompt=$(cat)
printf '%s\n' "$prompt" > "$FAKE/prompt-$FAKE_ID"
if [ "$FAKE_MODE" = late ]; then
  cmd=$(printf '%s\n' "$prompt" | sed -n 's/.*Read them with \(bash [^ ]* --inbox [^ ]*\) .*/\1/p' | head -1)
  $cmd > "$FAKE/inbox-read-$FAKE_ID"
fi
touch "$FAKE/started-$FAKE_ID"
if [ "$FAKE_MODE" = wait ] || [ "$FAKE_MODE" = late ]; then
  for _ in $(seq 400); do [ -e "$FAKE/go-$FAKE_ID" ] && break; sleep 0.05; done
fi
echo "final: first" > "$o"
EOF
chmod +x "$tmp/codex"
started() { for _ in $(seq 200); do [ -e "$tmp/started-$1" ] && return 0; sleep 0.05; done; return 1; }
run() { FAKE_ID=$1 FAKE_MODE=$2 bash "$here/sub-codex.sh" --cd "$tmp/work" --name "$1" "do the task"; }
send() { bash "$here/sub-codex.sh" --send "$@"; }

o=$(run plain quick); rc=$?
check "plain run: exit 0" $rc 0
check "plain run: three lines" "$(printf '%s\n' "$o" | wc -l | tr -d ' ')" 3
check "plain run: log line" "$(printf '%s\n' "$o" | sed -n 1p | grep -c "^log: $out/[0-9]\{8\}-[0-9]\{6\}-plain\.log$")" 1
check "plain run: tier line" "$(printf '%s\n' "$o" | sed -n 2p | grep -c '^tier: default, gpt-6.2-sol xhigh, Codex weekly ?% -> ?%$')" 1
check "plain run: final message" "$(printf '%s\n' "$o" | sed -n 3p)" "final: first"
check "plain run: no resume" "$([ -e "$tmp/resumes" ] && echo yes || echo no)" no
check "plain run: not running once over" "$(ls "$out"/*-plain.running 2>/dev/null | wc -l | tr -d ' ')" 0
check "the preamble gives the inbox command" "$(grep -c "bash $here/sub-codex.sh --inbox $out/[0-9-]*-plain[ ;]" "$tmp/prompt-plain")" 2

run alive wait > "$tmp/alive.out" & pid=$!
started alive
o=$(send alive "I tilted the camera"); rc=$?
check "alive run: queued at once" "$rc $o" "0 sub-codex: message 1 queued for alive; the run reads it between commands"
base=$(ls "$out"/*-alive.log); base=${base%.log}
o=$(bash "$here/sub-codex.sh" --inbox "$base")
check "inbox: the message" "$o" "$(printf -- '--- message 1 (%s) ---\nI tilted the camera' "$(date +%H:%M)")"
check "inbox: read only once" "$(bash "$here/sub-codex.sh" --inbox "$base")" ""
touch "$tmp/go-alive"; wait $pid
check "alive run: no resume for a message it read" "$([ -e "$tmp/resumes" ] && echo yes || echo no)" no
check "alive run: final message" "$(sed -n 3p "$tmp/alive.out")" "final: first"

run late late > "$tmp/late.out" & pid=$!
started late
check "late: the run read an empty inbox" "$(wc -c < "$tmp/inbox-read-late" | tr -d ' ')" 0
send late "the phone is plugged in now" > /dev/null
touch "$tmp/go-late"; wait $pid
check "late: resumed with the message" "$(grep -c 'the phone is plugged in now' "$tmp/resumes")" 1
check "late: resume says it came after the inbox read" "$(grep -c 'arrived after your last inbox read' "$tmp/resumes")" 1
check "late: final message of the resume" "$(sed -n 3p "$tmp/late.out")" "final: resumed"
check "late: not running once over" "$(ls "$out"/*-late.running 2>/dev/null | wc -l | tr -d ' ')" 0
rm -f "$tmp/resumes"

o=$(send plain "also list the tests you ran"); rc=$?
check "after the end: exit 0" $rc 0
check "after the end: log line" "$(printf '%s\n' "$o" | sed -n 1p | grep -c "^log: $out/[0-9-]*-plain\.log$")" 1
check "after the end: tier line" "$(printf '%s\n' "$o" | sed -n 2p | grep -c '^tier: default, gpt-6.2-sol xhigh')" 1
check "after the end: final message of the resume" "$(printf '%s\n' "$o" | sed -n 3p)" "final: resumed"
check "after the end: resumed with the text" \
  "$(grep -c '^Message from the caller (Claude Code): also list the tests you ran$' "$tmp/resumes")" 1
check "after the end: not running once over" "$(ls "$out"/*-plain.running 2>/dev/null | wc -l | tr -d ' ')" 0
o=$(send "$(ls "$out"/*-plain.log)" "and the coverage"); rc=$?
check "by log path: resumed" "$rc $(printf '%s\n' "$o" | sed -n 3p)" "0 final: resumed"

run dup wait > /dev/null & p1=$!
started dup; sleep 1.1; rm -f "$tmp/started-dup"
run dup wait > /dev/null & p2=$!
started dup
o=$(send dup "which one?"); rc=$?
check "two alive runs with one name: refused" $rc 6
check "two alive runs with one name: both logs listed" "$(printf '%s\n' "$o" | grep -c "^  $out/.*-dup\.log$")" 2
touch "$tmp/go-dup"; wait $p1 $p2

SUB_CODEX_ROUTE="claude reserve" bash "$here/sub-codex.sh" --cd "$tmp/work" --name handed "try" > /dev/null
check "handed to Claude: exit 5" $? 5
o=$(send handed "tell it"); rc=$?
check "message to a Claude handoff: exit 6" $rc 6
check "message to a Claude handoff: SendMessage" "$(printf '%s\n' "$o" | grep -c SendMessage)" 1
send nosuch "hello" > /dev/null; check "no run with that name: exit 6" $? 6
send plain > /dev/null 2>&1; check "no message: exit 2" $? 2

base=$(ls "$out"/*-alive.log); base=${base%.log}
mkdir "$base.lock"; echo 999999 > "$base.lock/pid"
printf -- '--- message 2 (10:00) ---\nsecond\n' >> "$base.inbox"
check "a dead holder's lock is broken" "$(bash "$here/sub-codex.sh" --inbox "$base" | tail -1)" second
chmod a-w "$base.seen"
o=$(bash "$here/sub-codex.sh" --inbox "$base")
check "seen not writable: every message with a note" \
  "$(printf '%s\n' "$o" | grep -c -e 'could not record' -e '^--- message')" 3
chmod u+w "$base.seen"

# --important while Astra is on (a fresh week at 1%): 6.3 once Codex's catalog lists it, 6.2 until then
ah="$tmp/astra-home"; mkdir -p "$ah/.codex/sessions/2026/12/11"
printf '{"payload":{"rate_limits":{"primary":{"window_minutes":10080,"used_percent":1,"resets_at":%s}}}}\n' \
  $(($(date +%s) + 518400)) > "$ah/.codex/sessions/2026/12/11/rollout-a.jsonl"
astra_tier() { HOME="$ah" FAKE_ID=$1 bash "$here/sub-codex.sh" --cd "$tmp/work" --name "$1" --important "x" | sed -n 2p; }
echo '{"models":[{"slug": "gpt-6.2-astra"}]}' > "$ah/.codex/models_cache.json"
check "important on Astra: 6.2 while the catalog lacks 6.3" "$(astra_tier a62 | grep -c ' gpt-6.2-astra ')" 1
echo '{"models":[{"slug": "gpt-6.2-astra"},{"slug": "gpt-6.3-astra"}]}' > "$ah/.codex/models_cache.json"
check "important on Astra: 6.3 once the catalog lists it" "$(astra_tier a63 | grep -c ' gpt-6.3-astra ')" 1
exit $fail
