#!/bin/bash
# Checks --confined, for prompts that hold text written by others: the folder rule stays the one of --cd, Codex works and
# writes only in the confined folder, without network, connectors or plugins, also when the run is resumed. On a
# throwaway home, with a fake codex (SUB_CODEX_BIN) that records its arguments. Never starts Codex.
here=$(cd "$(dirname "$0")" && pwd); fail=0
tmp=$(mktemp -d "${TMPDIR:-/tmp}/sub-codex-confined.XXXXXX") || exit 1
tmp=$(cd "$tmp" && pwd -P)
trap 'rm -rf "$tmp"' EXIT
check() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected $3, got $2"; fail=1; fi; }
mkdir -p "$tmp/home/.codex" "$tmp/home/.claude/config" "$tmp/home/work/app" "$tmp/personal" "$tmp/notes" "$tmp/out"
printf '{"sub_codex": {"folders": ["~/work"]}}' > "$tmp/home/.claude/config/project.json"
export HOME="$tmp/home" TMPDIR="$tmp/out" SUB_CODEX_ROUTE="codex normal" SUB_CODEX_BIN="$tmp/codex" FAKE="$tmp"
unset ITERM_SESSION_ID

# the fake codex: one file of arguments per call; the first call ends as when the model is full, if FAKE_FULL is set
cat > "$tmp/codex" <<'END'
#!/bin/bash
n=$(ls "$FAKE" | grep -c '^args-'); printf '%s\n' "$@" > "$FAKE/args-$n"
while [ $# -gt 0 ]; do [ "$1" = -o ] && out=$2; shift; done
echo "session id: fake-session-1"
if [ "$n" = 0 ] && [ -n "$FAKE_FULL" ]; then echo "Selected model is at capacity"; exit 1; fi
echo "final" > "$out"
END
chmod +x "$tmp/codex"
run() { rm -f "$tmp"/args-*; bash "$here/sub-codex.sh" "$@" > "$tmp/said" 2>&1; }
has() { grep -cxF -- "$2" "$tmp/args-$1" 2>/dev/null; }

run --cd "$HOME/work/app" --name plain "read it"; check "without --confined: exit 0" $? 0
check "without --confined: the arguments of always" "$(grep -v '\.md$' "$tmp/args-0" | tr '\n' ' ')" "exec -C $HOME/work/app \
-m gpt-6.2-sol -c model_reasoning_effort=xhigh -s workspace-write -c sandbox_workspace_write.network_access=true \
--skip-git-repo-check --color never -o - "
check "without --confined: nothing in the record" "$(grep -c '^confined' "$tmp"/out/sub-codex/*-plain.meta)" 0

run --cd "$tmp/personal" --confined "$tmp/notes" "read it"; check "--cd outside the folders: refused" $? 4
check "refused: codex not started" "$(ls "$tmp" | grep -c '^args-')" 0
run --cd "$HOME/work/app" --confined "$tmp/none" "read it"; check "missing folder: refused" $? 2
run --cd "$HOME/work/app" --confined "$tmp/notes" --full "read it"; check "with --full: refused" $? 2
run --cd "$HOME/work/app" --search --confined "$tmp/notes" "read it"; check "with --search: refused" $? 2
run --cd "$HOME/work/app" --gif --confined "$tmp/notes" "read it"; check "with --gif: refused" $? 2
run --cd "$HOME/work/app" --gif "draw it"; check "--gif: the image tool may animate" "$(has 0 features.image_generation_animation=true)" 1
run --cd "$HOME/work/app" --confined; check "without its folder: refused" $? 2

confined() { # $1 call, $2 name: what every call of a confined run must carry
  check "$2: no network" "$(has "$1" sandbox_workspace_write.network_access=false) $(grep -c 'network_access=true' "$tmp/args-$1")" "1 0"
  check "$2: the temp folders are closed" \
    "$(has "$1" sandbox_workspace_write.exclude_slash_tmp=true) $(has "$1" sandbox_workspace_write.exclude_tmpdir_env_var=true)" "1 1"
  check "$2: no other folder to write in" "$(has "$1" 'sandbox_workspace_write.writable_roots=[]')" 1
  check "$2: no settings of the user, no web search" "$(has "$1" --ignore-user-config) $(has "$1" web_search=disabled)" "1 1"
  check "$2: no connectors, no plugins" "$(has "$1" features.apps=false) $(has "$1" features.plugins=false)" "1 1"
  check "$2: no rule lets a command out of the sandbox" "$(has "$1" --ignore-rules)" 1
  check "$2: its temp files go in the folder" "$(has "$1" "shell_environment_policy.set.TMPDIR=\"$tmp/notes\"")" 1
}
FAKE_FULL=yes run --cd "$HOME/work/app" --confined "$tmp/notes" --name notes "read it"; check "confined run: exit 0" $? 0
check "confined run: works in the folder" "$(grep -xA1 -- -C "$tmp/args-0" | tail -1)" "$tmp/notes"
check "confined run: sandbox on" "$(grep -xA1 -- -s "$tmp/args-0" | tail -1)" workspace-write
confined 0 "first turn"
check "model full: resumed" "$(has 1 resume) $(has 1 fake-session-1) $(has 1 sandbox_mode=workspace-write)" "1 1 1"
confined 1 "resume after a full model"
rm -f "$tmp"/args-*
bash "$here/sub-codex.sh" --send notes "go on" > /dev/null 2>&1; check "message to a run that ended: exit 0" $? 0
confined 0 "resume with a message"
exit $fail
