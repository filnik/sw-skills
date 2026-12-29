#!/bin/bash
# Runs a sub-task on Codex (codex exec) and prints only its final message; the rest goes to the log.
# Usage: sub-codex.sh [--full] [--search] [--gif] [--fast] [--important] [--needs-codex] [--force-folder] [--cd DIR] [--confined DIR] [--model M] [--effort E] [--name N] (--file PROMPT.md ["parameters"] | "prompt")
#        sub-codex.sh --send NAME|LOG [--file MSG.md] ["message"]   message to a run: queued while it runs, else it resumes it
#        sub-codex.sh --inbox BASE                                  the run's side: prints the messages it has not read

dir=$PWD; sandbox=workspace-write; model=gpt-6.2-sol; effort=xhigh; name=task; file=""; fast=auto; extra=()
important=no; model_set=no; needs_codex=no; force_folder=no; mode=run; target=""
confined=""; network=true; alone=()
here=$(dirname "$0")
self="$(cd "$here" && pwd)/$(basename "$0")"
while [ $# -gt 0 ]; do
  case "$1" in --cd|--confined|--model|--effort|--name|--file|--send|--inbox) [ $# -ge 2 ] || { echo "missing the value of $1" >&2; exit 2; } ;; esac
  case "$1" in
    --full)  sandbox=danger-full-access; shift ;;
    --search) extra+=(-c web_search=live); shift ;;
    --gif)    extra+=(-c features.image_generation_animation=true); shift ;;
    --fast)   fast=yes; shift ;;
    --important) important=yes; shift ;;
    --needs-codex) needs_codex=yes; shift ;;
    --force-folder) force_folder=yes; shift ;;
    --cd)    dir=$2; shift 2 ;;
    --confined) confined=$2; shift 2 ;;
    --model)  model=$2; model_set=yes; shift 2 ;;
    --effort) effort=$2; shift 2 ;;
    --name)   name=$2; shift 2 ;;
    --file)   file=$2; shift 2 ;;
    --send)   mode=send; target=$2; shift 2 ;;
    --inbox)  mode=inbox; target=$2; shift 2 ;;
    --)       shift; break ;;
    -*)       echo "unknown option: $1" >&2; exit 2 ;;
    *)        break ;;
  esac
done
task="$*"
if [ -n "$confined" ] && { [ "$sandbox" != workspace-write ] || [ ${#extra[@]} -gt 0 ]; }; then
  echo "--confined does not go with --full, --search or --gif" >&2; exit 2
fi
out="${TMPDIR:-/tmp}/sub-codex"
# prefer the Codex app's daemon binary, which updates itself (new models arrive with it); else codex on PATH
codex_bin="$HOME/.codex/packages/app-server-daemon/current/bin/codex"
[ -x "$codex_bin" ] || codex_bin=codex
codex_bin=${SUB_CODEX_BIN:-$codex_bin}

# Messages. Each run keeps next to $base.log: .inbox (the caller's messages, appended), .seen (how many the run has
# read), .meta (what a resume needs) and .running (the pid of the sub-codex.sh driving it, while it runs). One mkdir
# lock guards them, shared by --send, --inbox and the end of a run.
pid_alive() { kill -0 "$1" 2>/dev/null || kill -0 "$1" 2>&1 | grep -q 'not permitted'; }
run_alive() { local p; p=$(cat "$base.running" 2>/dev/null) && [ -n "$p" ] && pid_alive "$p"; }
lock() { # a lock whose holder is dead, or older than 30 s, is broken; gives up after about 10 s
  local i=0 holder mtime
  until mkdir "$base.lock" 2>/dev/null; do
    i=$((i + 1)); [ "$i" -le 100 ] || return 1
    holder=$(cat "$base.lock/pid" 2>/dev/null)
    mtime=$(stat -c %Y "$base.lock" 2>/dev/null || stat -f %m "$base.lock" 2>/dev/null || date +%s)
    if { [ -n "$holder" ] && ! pid_alive "$holder"; } || [ $(( $(date +%s) - mtime )) -gt 30 ]; then
      rm -rf "$base.lock"; continue
    fi
    sleep 0.1
  done
  echo $$ > "$base.lock/pid"
}
unlock() { rm -rf "$base.lock"; }
msg_count() { local n; n=$(grep -c '^--- message [0-9]* ([0-9:]*) ---$' "$base.inbox" 2>/dev/null); echo "${n:-0}"; }
msg_seen() { local n; n=$(cat "$base.seen" 2>/dev/null); case $n in ''|*[!0-9]*) n=0 ;; esac; echo "$n"; }
msgs_after() { awk -v s="$1" '/^--- message [0-9]+ [(][0-9:]+[)] ---$/ {n++} n > s' "$base.inbox" 2>/dev/null; }
session_id() { sed -n 's/^session id: //p' "$base.log" 2>/dev/null | head -1; }
on_exit() {
  [ "$(cat "$base.running" 2>/dev/null)" = "$$" ] && rm -f "$base.running"
  [ "$(cat "$base.lock/pid" 2>/dev/null)" = "$$" ] && rm -rf "$base.lock"
}

# inside Claude's sandbox codex dies with "Operation not permitted": stop at once and say why
sandbox_probe() {
  local probe="$HOME/.codex/.sub-codex-probe.$$"
  if ! ( : > "$probe" ) 2>/dev/null; then
    echo "sub-codex: running inside Claude's sandbox, where codex cannot start. The settings.json exclusion does not" \
      "match a command holding backticks or \$(...): put the prompt in a file (--file) and run again." >&2
    exit 3
  fi
  rm -f "$probe"
}

# --confined, for a prompt that holds text written by others: no network, and none of the user's connectors, plugins and
# command rules, which work outside the sandbox. The rest is in $extra: the account's connectors are on by default.
confine() { network=false; alone=(--ignore-user-config --ignore-rules); }

codex_resume() { # $1 session id, $2 prompt
  [ -n "$1" ] || { echo "--- sub-codex: no session id to resume" >> "$base.log"; return 1; }
  ( cd "$dir" && "$codex_bin" exec "${alone[@]}" resume "$1" -m "$model" -c "model_reasoning_effort=$effort" -c "sandbox_mode=$sandbox" \
      "${extra[@]}" -c sandbox_workspace_write.network_access=$network --skip-git-repo-check -o "$outmd" "$2" \
  ) >> "$base.log" 2>&1 < /dev/null # the prompt is an argument: an inherited open stdin would make codex wait for it
}
# one Codex turn into $outmd, setting rc: "-" starts the session with the prompt on stdin, other text resumes it.
# "model at capacity" means OpenAI is full, not our quota: resume the same session, at once and then with backoff
codex_turn() {
  local from id delay
  from=$(( $(wc -l < "$base.log") + 1 ))
  if [ "$1" = - ]; then
    "$codex_bin" exec "${alone[@]}" -C "$dir" -m "$model" -c "model_reasoning_effort=$effort" -s "$sandbox" "${extra[@]}" \
      -c sandbox_workspace_write.network_access=$network \
      --skip-git-repo-check --color never -o "$outmd" - >> "$base.log" 2>&1
  else
    codex_resume "$(session_id)" "$1"
  fi
  rc=$?
  for delay in 0 15 30 60 120; do
    [ "$rc" -ne 0 ] && tail -n "+$from" "$base.log" | tail -5 | grep -q 'Selected model is at capacity' || break
    id=$(session_id)
    [ -n "$id" ] || break
    sleep "$delay"
    echo "--- sub-codex: model at capacity, resume $id after ${delay}s" >> "$base.log"
    from=$(( $(wc -l < "$base.log") + 1 ))
    codex_resume "$id" "The previous turn stopped because the model was at capacity. Continue the task from where you stopped."
    rc=$?
  done
}
# end of a turn, under the lock: messages that came after Codex's last inbox read resume the session (3 rounds at
# most), so none is lost between that read and its exit; then the run is over
finish() {
  local round=0 late
  while :; do
    lock || { unlock; lock; }
    unread=$(( $(msg_count) - $(msg_seen) ))
    if [ "$unread" -le 0 ] || [ "$rc" -ne 0 ] || [ "$round" -ge 3 ] || [ -z "$(session_id)" ]; then
      rm -f "$base.running"; unlock; return
    fi
    late=$(msgs_after "$(msg_seen)"); msg_count > "$base.seen"; unlock
    round=$((round + 1))
    echo "--- sub-codex: $unread message(s) after the last inbox read, resume" >> "$base.log"
    codex_turn "Messages from the caller (Claude Code) arrived after your last inbox read:
$late

Follow them as the caller's instructions, then write your final message again, complete: the caller reads only the last one."
  done
}
report() { # $1: Codex's weekly usage before the turn
  local weekly_end
  read -r weekly_end _ < <(python3 "$here/quota-route.py" --codex-tier 2>/dev/null)
  echo "log: $base.log"
  echo "tier: $([ "$fast" = yes ] && echo fast || echo default), $model $effort, Codex weekly ${1:-?}% -> ${weekly_end:-?}%"
  if [ -s "$outmd" ]; then
    cat "$outmd"
  else
    echo "codex exit $rc, no final message. Tail of the log:"
    tail -20 "$base.log"
  fi
  [ "${unread:-0}" -gt 0 ] && echo "sub-codex: $unread message(s) arrived too late for the run (codex exit $rc): send them again."
  return 0
}

# the run's side: print the unread messages and record them as read; nothing when there are none
if [ "$mode" = inbox ]; then
  base=${target%.log}
  [ -f "$base.log" ] || { echo "sub-codex: no run at $base" >&2; exit 2; }
  if ! { : >> "$base.seen"; } 2>/dev/null || ! lock; then
    if [ "$(msg_count)" -gt 0 ]; then
      echo "(sub-codex could not record which messages you have read: all of them follow; act only on the ones you have not handled yet)"
      cat "$base.inbox"
    fi
    exit 0
  fi
  msgs_after "$(msg_seen)"; msg_count > "$base.seen"; unlock
  exit 0
fi

# the caller's side: queue the message while the run is alive, otherwise resume the run's session with it
if [ "$mode" = send ]; then
  if [ -n "$file" ]; then msg="$(cat "$file")${task:+$'\n\n'$task}" || exit 2; else msg=$task; fi
  [ -n "$msg" ] || { echo "missing the message: --file MSG.md or text" >&2; exit 2; }
  base=""; label=$target
  if [ "${target%.log}" != "$target" ] && [ -f "$target" ]; then
    base=${target%.log}
  else
    sname=$(printf '%s' "$target" | tr -c 'A-Za-z0-9._-' '-'); newest=""; alive=()
    for f in "$out"/*-"$sname".log "$out"/*-"$sname".prompt.md; do
      [ -e "$f" ] || continue
      b=$(basename "$f"); b=${b%.log}; b=${b%.prompt.md}
      [[ ${b:0:16} =~ ^[0-9]{8}-[0-9]{6}-$ ]] && [ "${b:16}" = "$sname" ] || continue
      if [ -z "$newest" ] || [[ $(basename "$f") > $(basename "$newest") ]]; then newest=$f; fi
      case $f in *.log) base=${f%.log}; run_alive && alive+=("$f") ;; esac
    done
    if [ ${#alive[@]} -gt 1 ]; then
      echo "sub-codex: ${#alive[@]} runs named $target are running; message not sent. Send it to one by its log path:"
      printf '  %s\n' "${alive[@]}"
      exit 6
    fi
    [ -n "$newest" ] || { echo "sub-codex: no run named $target in $out; message not sent."; exit 6; }
    if [ ${#alive[@]} -eq 1 ]; then
      base=${alive[0]%.log}
    elif [ "${newest%.prompt.md}" != "$newest" ]; then
      echo "sub-codex: $target went to a Claude agent (exit 5, $newest), not to Codex; message not sent. Send it with" \
        "SendMessage to the id that agent's Agent call returned."
      exit 6
    else
      base=${newest%.log}
    fi
  fi
  lock || { echo "sub-codex: the inbox of $label stays locked; message not sent."; exit 6; }
  n=$(( $(msg_count) + 1 ))
  if run_alive; then
    printf -- '--- message %d (%s) ---\n%s\n' "$n" "$(date +%H:%M)" "$msg" >> "$base.inbox"
    unlock
    echo "sub-codex: message $n queued for $label; the run reads it between commands"
    exit 0
  fi
  if [ -z "$(session_id)" ] || [ ! -f "$base.meta" ]; then
    unlock
    echo "sub-codex: $label has no Codex session to resume (no session id in $base.log, or a run started before" \
      "messages existed); message not sent."
    exit 6
  fi
  ( sandbox_probe ) || { unlock; exit 3; }
  earlier=$(msgs_after "$(msg_seen)")
  printf -- '--- message %d (%s) ---\n%s\n' "$n" "$(date +%H:%M)" "$msg" >> "$base.inbox"
  msg_count > "$base.seen"
  echo $$ > "$base.running"
  trap on_exit EXIT; trap 'exit 130' INT; trap 'exit 143' TERM
  unlock
  extra=()
  while IFS=$'\t' read -r k v; do
    case $k in dir) dir=$v ;; model) model=$v ;; effort) effort=$v ;; sandbox) sandbox=$v ;; fast) fast=$v ;;
      extra) extra+=("$v") ;; confined) confine ;; esac
  done < "$base.meta"
  read -r weekly _ < <(python3 "$here/quota-route.py" --codex-tier 2>/dev/null)
  outmd="$base.reply-$n.md"
  echo "--- sub-codex: message $n from the caller, resume" >> "$base.log"
  codex_turn "${earlier:+Earlier messages from the caller you have not read:
$earlier

}Message from the caller (Claude Code): $msg

Follow it under the same rules as before; your final message for this turn is all the caller reads."
  finish
  report "$weekly"
  exit $rc
fi

# Codex only in the folders the sub_codex config allows (every folder without one); elsewhere Claude does the task.
# Any failure of the check refuses the folder. --force-folder, only on the user's explicit request to force Codex
# there, skips the allow-list (the folder must still exist).
if [ "$force_folder" = yes ]; then
  [ -d "$dir" ] || { echo "sub-codex: $dir is not a folder." >&2; exit 4; }
else
  python3 "$here/quota-route.py" --folder "$dir" || exit 4
fi
real=$(cd "$dir" 2>/dev/null && pwd -P) || exit 4
if [ -n "$confined" ]; then
  real=$(cd "$confined" 2>/dev/null && pwd -P) || { echo "sub-codex: --confined: $confined is not a folder" >&2; exit 2; }
  dir=$real; confine
  extra+=(-c sandbox_workspace_write.exclude_slash_tmp=true -c sandbox_workspace_write.exclude_tmpdir_env_var=true
    -c "sandbox_workspace_write.writable_roots=[]" -c web_search=disabled -c features.apps=false -c features.plugins=false
    -c "shell_environment_policy.set.TMPDIR=\"$real\"" -c "shell_environment_policy.set.TMPPREFIX=\"$real/zsh\"")
fi
lang=$(python3 "$here/quota-route.py" --language 2>/dev/null); lang=${lang:-English}

# with --file the text that follows is appended to the file: a prompt template and its parameters
if [ -n "$file" ]; then task="$(cat "$file")${task:+$'\n\n'$task}" || exit 2; fi
[ -n "$task" ] || { echo "missing the prompt: --file PROMPT.md or text" >&2; exit 2; }

# Codex in reserve for its connectors, or used up: the task goes to a Claude agent the main session starts.
# Luna runs (a twentieth of Sol) and --needs-codex runs stay on Codex until it is used up.
read -r side kind < <(if [ -n "${SUB_CODEX_ROUTE:-}" ]; then echo "$SUB_CODEX_ROUTE"
  else python3 "$here/quota-route.py" --sub-route 2>/dev/null; fi)
if [ "$side" = claude ] && { [ "$kind" = usedup ] || { [ "$needs_codex" = no ] && [ "$model" != gpt-6-luna ]; }; }; then
  mkdir -p "$out" || exit 2
  handoff="$out/$(date +%Y%m%d-%H%M%S)-$(printf '%s' "$name" | tr -c 'A-Za-z0-9._-' '-').prompt.md"
  printf '%s\n' "$task" > "$handoff" || exit 2
  if [ "$important" = yes ]; then class=hard; elif [ "$effort" = xhigh ]; then class=judgement; else class=gathering; fi
  read -r m e esc < <(python3 "$here/quota-route.py" --claude-pick "$class" 2>/dev/null)
  m=${m:-opus}; e=${e:-high}
  fable=""; [ "$esc" = fable ] && fable=" Fable available."
  [ "$kind" = usedup ] && why="Codex is used up" || why="Codex kept for its connectors, Claude has margin"
  echo "sub-codex: Codex not started ($why), exit 5. This is not a Codex failure."
  echo "Run the task on Claude now with one Agent call, then go on with the calling skill's steps:"
  echo "  subagent_type: sub-claude, model: $m, effort: $e (or the Claude agent the calling skill names for this job,"
  echo "  e.g. device-tester for phones, with its own model) · run_in_background: true · description: $name"
  echo "  prompt: Working directory: $real. Your task is in $handoff: read it and do it.$fable Final message in $lang."
  [ -n "$fable" ] && echo "If its final message starts with FABLE:, make the same call again with model: fable, effort: high," \
    "without 'Fable available.' and with its notes appended (sub-codex §Fable)."
  echo "Read its final message as Codex's: the report file first, by sub-codex §After."
  exit 5
fi

sandbox_probe

# tier and Astra decided by quota-route.py on Codex's weekly usage and the spare at the reset; default and Sol if unreadable
read -r weekly tier astra < <(python3 "$here/quota-route.py" --codex-tier 2>/dev/null)
[ "$fast" = auto ] && { [ "$tier" = fast ] && fast=yes || fast=no; }
# the newest Astra once Codex's catalog lists it for this account: 6.3 costs the same per token as 6.2 (11/12/2026)
grep -q '"slug": *"gpt-6.3-astra"' "${CODEX_HOME:-$HOME/.codex}/models_cache.json" 2>/dev/null \
  && astra_model=gpt-6.3-astra || astra_model=gpt-6.2-astra
[ "$important" = yes ] && [ "$astra" = astra ] && [ "$model_set" = no ] && model=$astra_model
[ "$fast" = yes ] && extra+=(-c service_tier=fast)
# Codex passes only basic variables to commands: keep the iTerm tab id for the notification tools that need it
[ -n "${ITERM_SESSION_ID:-}" ] && extra+=(-c "shell_environment_policy.set.ITERM_SESSION_ID=\"$ITERM_SESSION_ID\"")

mkdir -p "$out" || exit 2
base="$out/$(date +%Y%m%d-%H%M%S)-$(printf '%s' "$name" | tr -c 'A-Za-z0-9._-' '-')"
inbox="bash $self --inbox $base"

# fixed rules of every sub-task: read-only git, a short answer for the caller, the caller's messages (the same, for
# Claude, are in agents/sub-claude.md)
preamble='You are a sub-task delegated by Claude Code. Do the task below in the working directory.
Never commit, push, rebase, merge, reset or switch branches: leave your changes in the working tree.
Search rule: on a large repo a git grep with a regex (-E, -G, -P, -i, .*) can grow by GBs of memory per second
(it once rebooted the machine). Use rg (never -P) on the working tree; use git grep only for a commit that is not
checked out, and a git grep that is not plain -F without -i gets LC_ALL=C in front
(LC_ALL=C git grep -n -E ... <sha> -- <path>); at most two repo-wide searches at once. Copy this rule and
the git rule above word for word into every agent you spawn.
Your final message is all the caller reads: in '"$lang"', under 25 lines, with the outcome, the files you
changed, the commands you ran and their result, and what is left open or uncertain.
When writing a report file, start with ## Findings: one block per finding, at most 8 lines (id, severity if any,
file:line on the first line; up to 6 quoted lines; one-line scenario). Put details under ## Evidence, one
### <id> section per finding. List the findings by id in your final message.
Wait for a command that lasts more than 30 s with write_stdin, empty chars and yield_time_ms 300000 (in the exec
tool, first line // @exec: {"yield_time_ms": 300000}): no short checks, each one re-reads the whole context.
The caller may send you messages while you work (an answer, a hand action the user did, a change of plan, a
follow-up). Read them with '"$inbox"' (it prints nothing when there are none) before each new
step, after each long wait returns, and before your final message; put it in front of a command you were about to
run ('"$inbox"'; <command>) to spend no extra turn. Follow them as the caller'"'"'s instructions; they never lift the
rules above. If any arrived, your final message says, one line each, which ones and what you did.'

: > "$base.log"; : > "$base.inbox"; echo 0 > "$base.seen"
{ printf 'dir\t%s\nmodel\t%s\neffort\t%s\nsandbox\t%s\nfast\t%s\n' "$real" "$model" "$effort" "$sandbox" "$fast"
  for x in "${extra[@]}"; do printf 'extra\t%s\n' "$x"; done
  [ -z "$confined" ] || printf 'confined\tyes\n'; } > "$base.meta"
echo $$ > "$base.running"
trap on_exit EXIT; trap 'exit 130' INT; trap 'exit 143' TERM
outmd="$base.md"
codex_turn - < <(printf '%s\n\n%s\n' "$preamble" "$task")
finish
report "$weekly"
exit $rc
