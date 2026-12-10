#!/usr/bin/env bash
# Isaac Research Watch – end-to-end verification in a throwaway repository.
#
# Simulates .github/workflows/research-watch.yml with a real bare remote:
#   actions/checkout      -> fresh scratch repo cloned/pushed to a bare remote
#   prepare step          -> separate digest worktree; source checkout stays put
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
export RESEARCH_WATCH_WORKTREE="$SCRATCH/digest-worktree"
DIGESTS="$RESEARCH_WATCH_WORKTREE/research_digests"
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
  dirty="$(git -C "$REPO" status --porcelain)$(git -C "$RESEARCH_WATCH_WORKTREE" status --porcelain)"
  if [ -z "$dirty" ]; then ok "$1"; else bad "$1 (dirty: $dirty)"; fi
}
# Commits *ahead of main* — the baseline itself is shared history, not a digest commit.
remote_ahead() { git --git-dir="$REMOTE" rev-list --count "main..$BRANCH" 2>/dev/null || echo 0; }
local_ahead() { git -C "$REPO" rev-list --count "main..$BRANCH" 2>/dev/null || echo 0; }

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
    --out "$DIGESTS" --max-per-source 10 >/dev/null 2>"$SCRATCH/collector.err"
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
BEFORE_LOCAL="$(git rev-parse "$BRANCH")"
BEFORE_DIGEST_SUM="$(cat "$DIGESTS"/digest-*.md | cksum)"
run_collector "$FIX/run1.json"
if bash scripts/publish_research_watch.sh --publish >"$SCRATCH/publish2.log" 2>&1; then
  ok "run 2: publish exits 0"
else
  bad "run 2: publish failed"
fi
expect_eq "run 2: zero new commits locally" "$BEFORE_LOCAL" "$(git rev-parse "$BRANCH")"
expect_eq "run 2: remote still one commit ahead" "1" "$(remote_ahead)"
expect_eq "run 2: digest content untouched" "$BEFORE_DIGEST_SUM" "$(cat "$DIGESTS"/digest-*.md | cksum)"
expect_contains "run 2: explicit 0-commit message" "$SCRATCH/publish2.log" "0 commits"
expect_clean_tree "run 2: clean working tree"

# ── Run 3: mixed feed (old + new items) ─────────────────────────────────────
run_collector "$FIX/run2.json"
if grep -q 'id:arxiv:C-2' "$DIGESTS"/digest-*.md; then
  ok "mixed feed: new item C-2 reported"
else
  bad "mixed feed: new item C-2 missing"
fi
A_COUNT="$(grep -ho 'id:arxiv:A-1' "$DIGESTS"/digest-*.md | wc -l | tr -d ' ')"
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
cat > "$SCRATCH/gh-stub" <<'SH'
#!/usr/bin/env bash
printf 'unexpected PR invocation\n' >> "$PR_SENTINEL"
exit 0
SH
chmod +x "$SCRATCH/gh-stub"
export PR_SENTINEL="$SCRATCH/failed-push-pr"
set +e
PUSH_OUT="$(RESEARCH_WATCH_OPEN_PR=1 GH_TOKEN=scratch-token GH_BIN="$SCRATCH/gh-stub" bash scripts/publish_research_watch.sh --publish 2>&1)"
PUSH_CODE=$?
set -e
printf '%s\n' "$PUSH_OUT" >"$SCRATCH/publish4.log"
expect_eq "missing remote: exit code is soft 0" "0" "$PUSH_CODE"
expect_contains "missing remote: clear not-published message" "$SCRATCH/publish4.log" "NOT published"
expect_eq "missing remote: bare remote unchanged" "2" "$(remote_ahead)"
expect_eq "missing remote: local commit exists (not lost)" "3" "$(local_ahead)"
expect_clean_tree "missing remote: clean working tree"
if [ -e "$PR_SENTINEL" ]; then
  bad "failed push attempted a PR"
else
  ok "failed push skips PR invocation"
fi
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
expect_eq "protected: source checkout stays on main" "main" "$(git rev-parse --abbrev-ref HEAD)"
expect_eq "protected: bare remote untouched" "4" "$(remote_ahead)"


# ── Run 7: retry without new items preserves unpublished history ────────────
printf 'queued result\n' > "$DIGESTS/queued.md"
RESEARCH_WATCH_PUSH=0 bash scripts/publish_research_watch.sh --publish >"$SCRATCH/queued.log" 2>&1
QUEUED_SHA="$(git rev-parse "$BRANCH")"
bash scripts/publish_research_watch.sh --prepare >"$SCRATCH/reprepare.log" 2>&1
expect_eq "retry: prepare preserves unpublished commit" "$QUEUED_SHA" "$(git rev-parse "$BRANCH")"
bash scripts/publish_research_watch.sh --publish >"$SCRATCH/retry.log" 2>&1
expect_eq "retry: quiet run creates no commit" "$QUEUED_SHA" "$(git rev-parse "$BRANCH")"
expect_eq "retry: queued commit reaches remote" "$QUEUED_SHA" "$(git --git-dir="$REMOTE" rev-parse "$BRANCH")"

# ── Run 8: code checkout/index and collector revision remain independent ────
# Upgrade only the source collector. The digest branch retains its older copy.
python3 - <<'PY'
from pathlib import Path
path = Path("scripts/research_watch.py")
source = path.read_text()
needle = "def run_once(args: argparse.Namespace) -> int:\n"
assert needle in source
path.write_text(source.replace(needle, needle + '    Path(os.environ["COLLECTOR_SENTINEL"]).write_text("current collector")\n'))
PY
git add scripts/research_watch.py
git commit -qm "scratch: newer collector on main"
CURRENT_CODE_SHA="$(git rev-parse HEAD)"
printf 'unrelated staged work\n' > unrelated.txt
git add unrelated.txt
SOURCE_INDEX="$(git write-tree)"
SOURCE_STATUS="$(git status --porcelain)"
SOURCE_DIFF="$(git diff --cached --binary)"
export COLLECTOR_SENTINEL="$SCRATCH/current-collector"
bash scripts/publish_research_watch.sh --prepare >"$SCRATCH/current-prepare.log" 2>&1
run_collector "$FIX/run4.json"
printf 'current run data\n' > "$DIGESTS/current.txt"
bash scripts/publish_research_watch.sh --publish >"$SCRATCH/current-publish.log" 2>&1
expect_eq "source revision: new collector executed" "current collector" "$(cat "$COLLECTOR_SENTINEL")"
expect_eq "source checkout HEAD unchanged" "$CURRENT_CODE_SHA" "$(git rev-parse HEAD)"
expect_eq "source index unchanged" "$SOURCE_INDEX" "$(git write-tree)"
expect_eq "source status unchanged" "$SOURCE_STATUS" "$(git status --porcelain)"
expect_eq "source staged diff unchanged" "$SOURCE_DIFF" "$(git diff --cached --binary)"
expect_eq "digest commit contains only output" "research_digests/current.txt" "$(git show --format= --name-only "$BRANCH")"
if git cat-file -e "$BRANCH:unrelated.txt" 2>/dev/null; then
  bad "unrelated staged code leaked into digest branch"
else
  ok "unrelated staged code absent from digest branch"
fi
if git show "$BRANCH:scripts/research_watch.py" | grep -q COLLECTOR_SENTINEL; then
  bad "collector fixture unexpectedly upgraded on digest branch"
else
  ok "collector fixture remains old on digest branch"
fi

# ── Run 9: refuse an unrelated index in the digest worktree itself ──────────
printf 'do not publish code\n' > "$RESEARCH_WATCH_WORKTREE/other.txt"
git -C "$RESEARCH_WATCH_WORKTREE" add other.txt
DIGEST_INDEX="$(git -C "$RESEARCH_WATCH_WORKTREE" write-tree)"
DIGEST_HEAD="$(git rev-parse "$BRANCH")"
if bash scripts/publish_research_watch.sh --publish >"$SCRATCH/staged-refusal.log" 2>&1; then
  bad "unrelated digest index was accepted"
else
  ok "unrelated digest index refused"
fi
expect_eq "refusal: digest index preserved" "$DIGEST_INDEX" "$(git -C "$RESEARCH_WATCH_WORKTREE" write-tree)"
expect_eq "refusal: digest HEAD preserved" "$DIGEST_HEAD" "$(git rev-parse "$BRANCH")"
expect_contains "refusal: explanation identifies unrelated staged path" "$SCRATCH/staged-refusal.log" "unrelated staged path"
git -C "$RESEARCH_WATCH_WORKTREE" reset -q HEAD -- other.txt
rm "$RESEARCH_WATCH_WORKTREE/other.txt"

# ── Run 10: fresh checkout uses old digests but current scripts ─────────────
# main has a new collector and no digest commits; the remote has old code.
git clone -q --branch main "$REMOTE" "$SCRATCH/fresh"
cp "$REPO/scripts/research_watch.py" "$SCRATCH/fresh/scripts/research_watch.py"
(
  cd "$SCRATCH/fresh"
  export RESEARCH_WATCH_WORKTREE="$SCRATCH/fresh-digests"
  bash scripts/publish_research_watch.sh --prepare
  python3 scripts/research_watch.py --once --fixtures "$FIX/run1.json" \
    --sources arxiv,hackernews --out "$RESEARCH_WATCH_WORKTREE/research_digests"
  bash scripts/publish_research_watch.sh --publish
) >"$SCRATCH/fresh.log" 2>&1
expect_eq "fresh checkout: prior markers prevent duplicate commit" "$DIGEST_HEAD" "$(git --git-dir="$REMOTE" rev-parse "$BRANCH")"
expect_eq "fresh checkout: source branch stays main" "main" "$(git -C "$SCRATCH/fresh" branch --show-current)"

# ── Run 11: remote-only update fast-forwards; divergence never discards data ─
printf 'remote advance\n' > "$SCRATCH/fresh-digests/research_digests/remote.txt"
git -C "$SCRATCH/fresh-digests" add research_digests/remote.txt
git -C "$SCRATCH/fresh-digests" commit -qm "scratch: remote digest advance"
git -C "$SCRATCH/fresh-digests" push -q origin "HEAD:refs/heads/$BRANCH"
REMOTE_SHA="$(git --git-dir="$REMOTE" rev-parse "$BRANCH")"
bash scripts/publish_research_watch.sh --prepare >"$SCRATCH/ff.log" 2>&1
expect_eq "remote advance: local digest fast-forwards" "$REMOTE_SHA" "$(git rev-parse "$BRANCH")"
printf 'local divergent result\n' > "$DIGESTS/local-only.txt"
RESEARCH_WATCH_PUSH=0 bash scripts/publish_research_watch.sh --publish >"$SCRATCH/local-only.log" 2>&1
LOCAL_SHA="$(git rev-parse "$BRANCH")"
printf 'remote divergent result\n' > "$SCRATCH/fresh-digests/research_digests/remote-only.txt"
git -C "$SCRATCH/fresh-digests" add research_digests/remote-only.txt
git -C "$SCRATCH/fresh-digests" commit -qm "scratch: remote diverges"
git -C "$SCRATCH/fresh-digests" push -q origin "HEAD:refs/heads/$BRANCH"
REMOTE_SHA="$(git --git-dir="$REMOTE" rev-parse "$BRANCH")"
if bash scripts/publish_research_watch.sh --prepare >"$SCRATCH/diverged.log" 2>&1; then
  bad "divergent histories were silently accepted"
else
  ok "divergent histories require reconciliation"
fi
expect_eq "divergence: local commit preserved" "$LOCAL_SHA" "$(git rev-parse "$BRANCH")"
expect_eq "divergence: remote commit preserved" "$REMOTE_SHA" "$(git --git-dir="$REMOTE" rev-parse "$BRANCH")"
expect_eq "divergence: source index preserved" "$SOURCE_INDEX" "$(git write-tree)"
expect_contains "divergence: explicit error" "$SCRATCH/diverged.log" "histories diverged"

# ── Run 12: no-remote local use and invalid output directory ────────────────
git remote remove origin
bash scripts/publish_research_watch.sh --prepare >"$SCRATCH/no-remote.log" 2>&1
expect_eq "no remote: local branch history preserved" "$LOCAL_SHA" "$(git rev-parse "$BRANCH")"
bash scripts/publish_research_watch.sh --publish >>"$SCRATCH/no-remote.log" 2>&1
expect_contains "no remote: publication explicitly skipped" "$SCRATCH/no-remote.log" "push skipped"
for invalid_dir in . ../outside /tmp/out research_digests/../scripts; do
  if RESEARCH_WATCH_DIR="$invalid_dir" bash scripts/publish_research_watch.sh --publish >"$SCRATCH/invalid-dir.log" 2>&1; then
    bad "invalid output directory '$invalid_dir' accepted"
  else
    ok "invalid output directory '$invalid_dir' refused"
  fi
done

# ── Run 13: default worktree and literal directory names ────────────────────
mkdir "$SCRATCH/default-repo"
(
  cd "$SCRATCH/default-repo"
  git init -q -b main
  git config user.name scratch-agent
  git config user.email scratch@example.invalid
  printf 'baseline\n' > README.md
  git add README.md
  git commit -qm baseline
  unset RESEARCH_WATCH_WORKTREE
  bash "$REPO/scripts/publish_research_watch.sh" --prepare
  default_worktree="$(git rev-parse --path-format=absolute --git-common-dir)/research-watch-worktree"
  mkdir "$default_worktree/digests[1]" "$default_worktree/digests1"
  printf 'allowed\n' > "$default_worktree/digests[1]/report.md"
  printf 'unrelated\n' > "$default_worktree/digests1/other.md"
  RESEARCH_WATCH_DIR='digests[1]' bash "$REPO/scripts/publish_research_watch.sh" --publish
  expect_eq "literal directory: only requested output committed" "digests[1]/report.md" "$(git show --format= --name-only research-watch)"
  expect_eq "default worktree: source stays main" "main" "$(git branch --show-current)"
) >"$SCRATCH/default-worktree.log" 2>&1 || { cat "$SCRATCH/default-worktree.log"; exit 1; }
# Assertions in the subshell must propagate failures as well as print their results.
expect_contains "default worktree and literal output verified" "$SCRATCH/default-worktree.log" "PASS  literal directory"
if grep -q '^FAIL ' "$SCRATCH/default-worktree.log"; then
  bad "default-worktree regression"; cat "$SCRATCH/default-worktree.log"
else
  ok "default-worktree assertions passed"
fi

echo
if [ "$FAIL" -ne 0 ]; then
  echo "RESEARCH-WATCH SELFTEST: FAILED ($FAIL failed, $PASS passed)"
  exit 1
fi
echo "RESEARCH-WATCH SELFTEST: PASSED ($PASS checks)"
echo "scratch repo removed; real repository untouched"
