#!/usr/bin/env bash
# Isaac Research Watch – end-to-end verification in a throwaway repository.
#
# Simulates .github/workflows/research-watch.yml with a real bare remote:
#   actions/checkout      -> fresh scratch repo cloned/pushed to a bare remote
#   prepare step          -> publish_research_watch.sh --prepare
#   runner step           -> research_watch.py --once --fixtures (deterministic)
#   add/commit/push/PR    -> publish_research_watch.sh --publish
#
# Proves:
#   1. fresh run       = exactly one commit, only on research-watch; main untouched
#   2. second quiet run= zero commits, clean tree (no latest.json/state rewrite)
#   3. mixed feed      = only genuinely new items are added (marker dedupe)
#   4. missing remote  = soft push failure, exit 0, remote unchanged
#   5. missing token   = soft PR skip, exit 0
#   6. main/master     = hard refusal, exit 1, no commit, nothing checked out
#
# Never touches the real repository or its remotes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRATCH="$(mktemp -d "${TMPDIR:-/tmp}/isaac-rw-selftest.XXXXXX")"
trap 'rm -rf "$SCRATCH"' EXIT

REPO="$SCRATCH/repo"
REMOTE="$SCRATCH/remote.git"
FIX="$SCRATCH/fixtures"
BRANCH="research-watch"
PASS=0
FAIL=0

ok() { printf 'PASS  %s\n' "$*"; PASS=$((PASS + 1)); }
bad() { printf 'FAIL  %s\n' "$*" >&2; FAIL=$((FAIL + 1)); }
expect_eq() { # label expected actual
  if [ "$2" = "$3" ]; then ok "$1 ($3)"; else bad "$1 (expected '$2', got '$3')"; fi
}
expect_contains() { # label file needle
  if grep -q -- "$3" "$2" 2>/dev/null; then ok "$1"; else bad "$1 (missing '$3' in $2)"; fi
}
expect_clean_tree() {
  local dirty
  dirty="$(git -C "$REPO" status --porcelain)"
  if [ -z "$dirty" ]; then ok "$1"; else bad "$1 (dirty: $dirty)"; fi
}
# Commits *ahead of main* — the baseline itself is shared history, not a digest commit.
remote_ahead() { git --git-dir="$REMOTE" rev-list --count "main..$BRANCH" 2>/dev/null || echo 0; }
local_ahead() { git -C "$REPO" rev-list --count "main..HEAD" 2>/dev/null || echo 0; }

mkdir -p "$REPO/scripts" "$REPO/.github/workflows" "$FIX"
cp "$ROOT/scripts/research_watch.py" "$REPO/scripts/"
cp "$ROOT/scripts/publish_research_watch.sh" "$REPO/scripts/"
cp "$ROOT/.github/workflows/research-watch.yml" "$REPO/.github/workflows/"
chmod +x "$REPO/scripts/publish_research_watch.sh"

# ── Run 0: workflow token scopes ────────────────────────────────────────────
# The copied `permissions:` block is exactly what a real run gets: `contents`
# for the digest push, `pull-requests` for RESEARCH_WATCH_OPEN_PR=1 (gh pr create).
expect_contains "workflow grants contents: write" "$REPO/.github/workflows/research-watch.yml" "^  contents: write"
expect_contains "workflow grants pull-requests: write" "$REPO/.github/workflows/research-watch.yml" "^  pull-requests: write"

cat > "$FIX/run1.json" <<'JSON'
[
  {"source": "arxiv", "id": "A-1", "title": "Agent Memory One", "url": "https://example.invalid/a1", "published": "2026-11-29"},
  {"source": "arxiv", "id": "B-1", "title": "Agent Memory Two", "url": "https://example.invalid/b1", "published": "2026-11-29"},
  {"source": "hackernews", "id": "H-1", "title": "Why local memory matters", "url": "https://example.invalid/h1", "published": "2026-11-29"}
]
JSON

# Same feed next run: old items repeated + one genuinely new item (mixed feed).
cat > "$FIX/run2.json" <<'JSON'
[
  {"source": "arxiv", "id": "A-1", "title": "Agent Memory One", "url": "https://example.invalid/a1", "published": "2026-11-29"},
  {"source": "arxiv", "id": "B-1", "title": "Agent Memory Two", "url": "https://example.invalid/b1", "published": "2026-11-29"},
  {"source": "arxiv", "id": "C-2", "title": "Agent Memory Three", "url": "https://example.invalid/c2", "published": "2026-11-30"},
  {"source": "hackernews", "id": "H-1", "title": "Why local memory matters", "url": "https://example.invalid/h1", "published": "2026-11-29"}
]
JSON

cat > "$FIX/run3.json" <<'JSON'
[
  {"source": "arxiv", "id": "D-3", "title": "Soft Push Item", "url": "https://example.invalid/d3", "published": "2026-11-30"}
]
JSON

cat > "$FIX/run4.json" <<'JSON'
[
  {"source": "arxiv", "id": "E-4", "title": "Soft PR Item", "url": "https://example.invalid/e4", "published": "2026-11-30"}
]
JSON

cd "$REPO"
git init -q -b main
git config user.name "scratch-agent"
git config user.email "scratch@example.invalid"
git add -A
git commit -qm "scratch baseline (workflow + scripts)"
MAIN_SHA="$(git rev-parse HEAD)"
git init -q --bare "$REMOTE"
git remote add origin "$REMOTE"
git push -q -u origin main

run_collector() {
  python3 scripts/research_watch.py --once \
    --fixtures "$1" --sources arxiv,hackernews \
    --out research_digests --max-per-source 10 >/dev/null 2>"$SCRATCH/collector.err"
}

# ── Run 1: fresh state ───────────────────────────────────────────────────────
if bash scripts/publish_research_watch.sh --prepare >"$SCRATCH/prepare1.log" 2>&1; then
  ok "prepare creates branch on fresh remote"
else
  bad "prepare failed on fresh remote"; cat "$SCRATCH/prepare1.log" >&2
fi
run_collector "$FIX/run1.json"
if bash scripts/publish_research_watch.sh --publish >"$SCRATCH/publish1.log" 2>&1; then
  ok "publish exits 0"
else
  bad "publish failed on first run"; cat "$SCRATCH/publish1.log" >&2
fi
expect_eq "run 1: main commit count unchanged" "1" "$(git rev-list --count main)"
expect_eq "run 1: main SHA unchanged" "$MAIN_SHA" "$(git rev-parse main)"
expect_eq "run 1: exactly one commit ahead of main" "1" "$(remote_ahead)"
if git --git-dir="$REMOTE" ls-tree -r --name-only "$BRANCH" | grep -q '^research_digests/digest-.*\.md$'; then
  ok "run 1: remote commit contains digest file"
else
  bad "run 1: digest file missing on remote"
fi
if git --git-dir="$REMOTE" ls-tree -r --name-only "$BRANCH" | grep -qx 'research_digests/state.json'; then
  ok "run 1: remote commit contains state.json"
else
  bad "run 1: state.json missing on remote"
fi
expect_contains "run 1: push reported" "$SCRATCH/publish1.log" "pushed"
expect_clean_tree "run 1: clean working tree"

# ── Run 2: same feed, no new items ───────────────────────────────────────────
BEFORE_LOCAL="$(git rev-parse HEAD)"
BEFORE_DIGEST_SUM="$(cat research_digests/digest-*.md | cksum)"
run_collector "$FIX/run1.json"
if bash scripts/publish_research_watch.sh --publish >"$SCRATCH/publish2.log" 2>&1; then
  ok "run 2: publish exits 0"
else
  bad "run 2: publish failed"
fi
expect_eq "run 2: zero new commits locally" "$BEFORE_LOCAL" "$(git rev-parse HEAD)"
expect_eq "run 2: remote still one commit ahead" "1" "$(remote_ahead)"
expect_eq "run 2: digest content untouched" "$BEFORE_DIGEST_SUM" "$(cat research_digests/digest-*.md | cksum)"
expect_contains "run 2: explicit 0-commit message" "$SCRATCH/publish2.log" "0 commits"
expect_clean_tree "run 2: clean working tree"

# ── Run 3: mixed feed (old + new items) ─────────────────────────────────────
run_collector "$FIX/run2.json"
if grep -q 'id:arxiv:C-2' research_digests/digest-*.md; then
  ok "mixed feed: new item C-2 reported"
else
  bad "mixed feed: new item C-2 missing"
fi
A_COUNT="$(grep -ho 'id:arxiv:A-1' research_digests/digest-*.md | wc -l | tr -d ' ')"
expect_eq "mixed feed: old item A-1 not re-reported" "1" "$A_COUNT"
if bash scripts/publish_research_watch.sh --publish >"$SCRATCH/publish3.log" 2>&1; then
  ok "mixed feed: publish exits 0"
else
  bad "mixed feed: publish failed"
fi
expect_eq "mixed feed: exactly one added commit" "2" "$(remote_ahead)"
expect_clean_tree "mixed feed: clean working tree"

# ── Run 4: missing remote -> soft push failure ──────────────────────────────
git remote set-url origin "$SCRATCH/does-not-exist.git"
run_collector "$FIX/run3.json"
set +e
PUSH_OUT="$(bash scripts/publish_research_watch.sh --publish 2>&1)"
PUSH_CODE=$?
set -e
printf '%s\n' "$PUSH_OUT" >"$SCRATCH/publish4.log"
expect_eq "missing remote: exit code is soft 0" "0" "$PUSH_CODE"
expect_contains "missing remote: clear not-published message" "$SCRATCH/publish4.log" "NOT published"
expect_eq "missing remote: bare remote unchanged" "2" "$(remote_ahead)"
expect_eq "missing remote: local commit exists (not lost)" "3" "$(local_ahead)"
expect_clean_tree "missing remote: clean working tree"
git remote set-url origin "$REMOTE"

# ── Run 5: missing token -> soft PR skip ────────────────────────────────────
run_collector "$FIX/run4.json"
set +e
PR_OUT="$(RESEARCH_WATCH_OPEN_PR=1 GH_TOKEN= GITHUB_TOKEN= bash scripts/publish_research_watch.sh --publish 2>&1)"
PR_CODE=$?
set -e
printf '%s\n' "$PR_OUT" >"$SCRATCH/publish5.log"
expect_eq "missing token: exit code is soft 0" "0" "$PR_CODE"
expect_contains "missing token: PR skipped message" "$SCRATCH/publish5.log" "PR skipped"
expect_eq "missing token: queued commits published" "4" "$(remote_ahead)"
expect_clean_tree "missing token: clean working tree"

# ── Run 6: protected branch -> hard refusal ─────────────────────────────────
# The digest branch is the only writable ref: main/master (also as origin/main,
# refs/heads/main) must be refused before any checkout, commit or push.
BEFORE_MAIN_SHA="$(git rev-parse main)"
BEFORE_HEAD_SHA="$(git rev-parse HEAD)"
BEFORE_AHEAD="$(local_ahead)"
PB_N=0
for pb in main master origin/main refs/heads/main; do
  PB_N=$((PB_N + 1))
  PB_LOG="$SCRATCH/publish6-$PB_N.log"
  set +e
  PB_PREPARE_OUT="$(RESEARCH_WATCH_BRANCH="$pb" bash scripts/publish_research_watch.sh --prepare 2>&1)"
  PB_PREPARE_CODE=$?
  PB_PUBLISH_OUT="$(RESEARCH_WATCH_BRANCH="$pb" bash scripts/publish_research_watch.sh --publish 2>&1)"
  PB_PUBLISH_CODE=$?
  set -e
  printf '%s\n--publish--\n%s\n' "$PB_PREPARE_OUT" "$PB_PUBLISH_OUT" >"$PB_LOG"
  expect_eq "protected '$pb': --prepare refused with exit 1" "1" "$PB_PREPARE_CODE"
  expect_eq "protected '$pb': --publish refused with exit 1" "1" "$PB_PUBLISH_CODE"
  expect_contains "protected '$pb': refusal is explicit" "$PB_LOG" "protected branch"
done
expect_eq "protected: main SHA untouched" "$BEFORE_MAIN_SHA" "$(git rev-parse main)"
expect_eq "protected: no commit created" "$BEFORE_AHEAD" "$(local_ahead)"
expect_eq "protected: HEAD unchanged" "$BEFORE_HEAD_SHA" "$(git rev-parse HEAD)"
expect_eq "protected: still on digest branch" "$BRANCH" "$(git rev-parse --abbrev-ref HEAD)"
expect_eq "protected: bare remote untouched" "4" "$(remote_ahead)"

echo
if [ "$FAIL" -ne 0 ]; then
  echo "RESEARCH-WATCH SELFTEST: FAILED ($FAIL failed, $PASS passed)"
  exit 1
fi
echo "RESEARCH-WATCH SELFTEST: PASSED ($PASS checks)"
echo "scratch repo removed; real repository untouched"
