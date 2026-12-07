#!/usr/bin/env bash
# Security review before a deploy and at the end of big sessions.
# Claude (Sonnet, read only) rereads the changes since the last approved commit. Usage: security_review.sh [repo]
# Exits 0 and approves the commit if there are no high or critical flaws, 1 if there are, 2 on errors.
set -u
git() { command git -c core.fsmonitor=false "$@"; }  # a tampered local repo must not run code through fsmonitor
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=${METODO_DATA:-$HOME/.claude/metodo}
APPROVED=$DATA/approved.txt
LOG=$DATA/security-log
mkdir -p "$LOG"
repo=$(git -C "${1:-.}" rev-parse --show-toplevel 2>/dev/null) || { echo "Not a git repo: ${1:-.}"; exit 2; }
cd "$repo" || exit 2
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "Uncommitted changes in $repo: commit first, the review is for a commit."; exit 2
fi
head=$(git rev-parse HEAD)
grep -q "^$head " "$APPROVED" 2>/dev/null && { echo "OK: $head already reviewed."; exit 0; }

# base = last approved commit that is in HEAD's history (newest first)
base=""
for s in $(awk '{a[NR]=$1} END {for (i = NR; i > 0; i--) print a[i]}' "$APPROVED" 2>/dev/null); do
  git merge-base --is-ancestor "$s" HEAD 2>/dev/null && { base=$s; break; }
done
# shortcut: the first time, a repo rereads only the last 7 days; run a full audit for older code
[ -z "$base" ] && base=$(git rev-list -1 --before="7 days ago" HEAD)
[ -z "$base" ] && base=$(git hash-object -t tree /dev/null)  # repo younger than 7 days: everything

if [ -z "$(git diff --name-only "$base" "$head")" ]; then
  echo "$head $repo $(date '+%Y-%m-%d %H:%M') no-changes" >> "$APPROVED"; echo "OK: no changes since $base."; exit 0
fi

out=$LOG/$(basename "$repo")-$(date '+%Y%m%d-%H%M%S').md
echo "Reviewing $repo from ${base:0:7} to ${head:0:7}: $(git diff --shortstat "$base" "$head")"
# the script prepares diff and log: the reviewer only gets Read, Grep and Glob (git diff --output could write files)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
git diff "$base" "$head" > "$work/changes.diff"
git log --stat "$base..$head" > "$work/commits.txt"
prompt="Security review before a deploy. Repo: $repo.
Changes to review: $work/changes.diff (git diff $base $head) and $work/commits.txt (the commits); read whole files of the repo for context too.
Look only for flaws that can really be exploited, introduced or touched by these changes: missing or bypassable authorization,
other users' or tenants' data (IDOR, multi-tenant), injection (SQL, shell, HTML in emails, XSS), secrets in code,
predictable or non-expiring tokens, unverified webhooks, SSRF, path traversal, payments the client can tamper with,
public paid endpoints without limits, wide CORS with credentials.
Do not report missing headers without an exploit, generic theories or style.
Severity: critical = anonymous attacker gets money, everyone's data or control; high = authorization bypass, other users' data,
tamperable payments; medium = limited leak, cost abuse, injection with preconditions; low = the rest.
Rules: read only, no network requests, never print secret values or personal data.
For each problem: severity, file:line, attack scenario in one line, smallest fix.
End your answer with the verdict and write nothing after it: the LAST line must be exactly 'VERDICT: OK' if there are
no high or critical flaws, otherwise 'VERDICT: BLOCK'. Any note goes above the verdict."

nice -n 19 claude -p "$prompt" --model sonnet --no-session-persistence \
  --add-dir "$work" --tools Read Grep Glob --strict-mcp-config --allowedTools Read Grep Glob \
  --disallowedTools Bash Edit Write NotebookEdit WebFetch WebSearch > "$out" 2>&1
# only the last line counts: a "VERDICT: OK" quoted in the middle of the text does not unlock
verdict=$(python3 "$HERE/security_review.py" --verdict "$out")
cat "$out"
echo "Report: $out"
case $verdict in
  "VERDICT: OK") echo "$head $repo $(date '+%Y-%m-%d %H:%M') ${base:0:7}" >> "$APPROVED"; echo "OK: deploy unlocked."; exit 0 ;;
  "VERDICT: BLOCK") echo "BLOCKED: high or critical flaws, fix them and run it again."; exit 1 ;;
  *) echo "Error: the review gave no verdict."; exit 2 ;;
esac
