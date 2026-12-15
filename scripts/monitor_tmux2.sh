#!/bin/bash
# Fixed supervisor sampler for tmux session 2 - Kilo CLI (bounded, temporary analysis)
# Fixes vs .bak: per-field tmux queries (no '|' delimiter), validated child-of-pane kilo PID
# (no broad pgrep -f fallback), unit-separator encoding, normalised hash (spinner/sidebar
# stripped), explicit state flags, snapshot-on-transition only, MAX_SAMPLES bounded exit.
TARGET="${TARGET:-2}"
LOG="${LOG:-/tmp/kilo/tmux2-supervisor-fixed.log}"
SNAPDIR="${SNAPDIR:-/tmp/kilo/tmux2-snaps-fixed}"
MAX_SAMPLES="${MAX_SAMPLES:-24}"
INTERVAL="${INTERVAL:-5}"
MAX_SNAPS="${MAX_SNAPS:-12}"
CUR="/tmp/kilo/.tmux2-cur-fixed"
US=$(printf '\037')
mkdir -p "$SNAPDIR"
if [ ! -f "$LOG" ]; then
  printf 'ts\037dead\037cmd\037title\037pane_pid\037kilo_pid\037kstat\037kcpu\037kmem\037ketime\037normhash\037rawhash\037lines\037permission\037busy\037goal_paused\037pending_input\037tool_child\037error\n' > "$LOG"
fi
sanitize() { printf '%s' "$1" | tr '\n\r' '  ' | cut -c1-90; }
normalize() {
  # left pane only (cols 1-115 cuts right sidebar), strip spinner/progress glyphs, rtrim
  cut -c1-115 "$1" \
    | sed -E 's/[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏⠾⠽⠻⠿⬝■]//g; s/[[:space:]]+$//'
}
pending_input() {
  cut -c1-115 "$1" | awk '
    function strip(s){ sub(/^ *┃ */,"",s); sub(/^ +/,"",s); sub(/[ \t]+$/,"",s); return s }
    { l[NR]=$0 }
    END {
      d=0; for(i=NR;i>=1;i--){ if(l[i] ~ /Debug  ·/) { d=i; break } }
      if(d<4){ print "-"; exit }
      if(strip(l[d-1])!="" || strip(l[d-4])!=""){ print "-"; exit }
      out=""
      for(j=d-3;j<=d-2;j++){ s=strip(l[j]); if(s!="") out=out s " " }
      if(out=="") out="-"
      print out
    }'
}
prev_sig=""; snapcount=0; i=0; stop_reason="MAX_SAMPLES"
while [ "$i" -lt "$MAX_SAMPLES" ]; do
  i=$((i+1))
  ts=$(date -Is)
  dead=$(tmux list-panes -t "$TARGET" -F '#{pane_dead}' 2>/dev/null | head -n1)
  if [ -z "$dead" ]; then
    printf '%s%sSESSION_MISSING\n' "$ts" "$US" >> "$LOG"; echo "$ts SESSION_MISSING"; stop_reason="SESSION_MISSING"; break
  fi
  cmd=$(tmux list-panes -t "$TARGET" -F '#{pane_current_command}' 2>/dev/null | head -n1)
  title=$(tmux list-panes -t "$TARGET" -F '#{pane_title}' 2>/dev/null | head -n1)
  pane_pid=$(tmux list-panes -t "$TARGET" -F '#{pane_pid}' 2>/dev/null | head -n1)
  kilo_pid="UNKNOWN"
  case "$pane_pid" in
    ''|*[!0-9]*) pane_pid="INVALID" ;;
    *)
      for child in $(pgrep -P "$pane_pid" 2>/dev/null); do
        if tr '\0' ' ' < "/proc/$child/cmdline" 2>/dev/null | grep -q kilo; then kilo_pid="$child"; break; fi
      done ;;
  esac
  kstat=""; kcpu=""; kmem=""; ket=""
  if [ "$kilo_pid" != "UNKNOWN" ]; then
    read -r kstat kcpu kmem ket < <(ps -o stat=,pcpu=,pmem=,etime= -p "$kilo_pid" 2>/dev/null)
  fi
  tmux capture-pane -t "$TARGET" -p > "$CUR" 2>/dev/null
  normhash=$(normalize "$CUR" | sha256sum | cut -c1-12)
  rawhash=$(sha256sum "$CUR" 2>/dev/null | cut -c1-12)
  lines=$(wc -l < "$CUR" 2>/dev/null | tr -d ' ')
  perm=0; rg -q 'Permission required' "$CUR" 2>/dev/null && perm=1
  busy=0; rg -q 'esc interrupt' "$CUR" 2>/dev/null && busy=1
  rg -q 'Thought:' "$CUR" 2>/dev/null && busy=1
  goal=0; rg -q 'Goal paused' "$CUR" 2>/dev/null && goal=1
  pend=$(sanitize "$(pending_input "$CUR")")
  tool_child="none"
  if [ "$kilo_pid" != "UNKNOWN" ]; then
    tc=$(ps --ppid "$kilo_pid" -o pid=,comm= 2>/dev/null | head -n1 | tr -s ' ')
    [ -n "$tc" ] && tool_child=$(sanitize "$tc")
  fi
  errn=$(rg -i 'error' "$CUR" 2>/dev/null | rg -v 'monitor_tmux2|tmux2-supervisor' | wc -l | tr -d ' ')
  printf '%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s%s\n' \
    "$ts" "$US" "$dead" "$US" "$(sanitize "$cmd")" "$US" "$(sanitize "$title")" "$US" "$pane_pid" "$US" "$kilo_pid" "$US" "$kstat" "$US" "$kcpu" "$US" "$kmem" "$US" "$ket" "$US" "$normhash" "$US" "$rawhash" "$US" "$lines" "$US" "$perm" "$US" "$busy" "$US" "$goal" "$US" "$pend" "$US" "$tool_child" "$US" "$errn" >> "$LOG"
  echo "$ts dead=$dead cmd=$cmd kilo=$kilo_pid norm=$normhash perm=$perm busy=$busy goal=$goal pend=$pend tool=$tool_child err=$errn"
  sig="$perm/$busy/$goal/$normhash"
  if [ "$sig" != "$prev_sig" ] && [ "$snapcount" -lt "$MAX_SNAPS" ]; then
    cp "$CUR" "$SNAPDIR/$(date +%Y%m%dT%H%M%S)-$normhash.txt" 2>/dev/null; snapcount=$((snapcount+1)); prev_sig="$sig"
  fi
  [ "$dead" = "1" ] && { stop_reason="PANE_DEAD"; break; }
  [ "$i" -lt "$MAX_SAMPLES" ] && sleep "$INTERVAL"
done
printf '%s%sSTOP%sreason=%s%ssamples=%s%ssnaps=%s\n' "$(date -Is)" "$US" "$US" "$stop_reason" "$US" "$i" "$US" "$snapcount" >> "$LOG"
echo "STOP reason=$stop_reason samples=$i snaps=$snapcount log=$LOG"
