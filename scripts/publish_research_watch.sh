#!/usr/bin/env bash
# Isaac Research Watch – branch prepare + digest publish.
#
# Split on purpose:
#   --prepare   fetch/create a separate digest worktree BEFORE the runner writes
#               there; scripts always execute from the original code checkout
#   --publish   stage, commit, push; push/PR failures are soft warnings (exit 0)
#
# Exit codes:
#   0  success, nothing to do, or soft publish failure (missing remote/token)
#   1  real local failure (not a git repo, cannot check out, commit failed)
#
# Env:
#   RESEARCH_WATCH_BRANCH   default research-watch; main/master are hard-refused
#   RESEARCH_WATCH_REMOTE   default origin
#   RESEARCH_WATCH_WORKTREE separate worktree path (default .git/research-watch-worktree)
#   RESEARCH_WATCH_DIR      relative output directory in that worktree (default research_digests)
#   RESEARCH_WATCH_PUSH     "0" disables push (commit stays local)
#   RESEARCH_WATCH_OPEN_PR  "1" attempts `gh pr create` (soft, default off)
#   GH_TOKEN / GITHUB_TOKEN optional token for gh
#   GH_BIN                  default gh
set -euo pipefail

MODE="${1:-}"
BRANCH="${RESEARCH_WATCH_BRANCH:-research-watch}"
REMOTE="${RESEARCH_WATCH_REMOTE:-origin}"
DIR="${RESEARCH_WATCH_DIR:-research_digests}"
WORKTREE="${RESEARCH_WATCH_WORKTREE:-}"
PUSH="${RESEARCH_WATCH_PUSH:-1}"
OPEN_PR="${RESEARCH_WATCH_OPEN_PR:-0}"
GH_BIN="${GH_BIN:-gh}"
MESSAGE="${RESEARCH_WATCH_MESSAGE:-research-watch: digest $(date -u +%Y-%m-%dT%H:%MZ)}"

log() { printf '%s\n' "$*"; }
soft() { log "::warning::$*"; log "publish: soft-fail (exit 0) — $*"; exit 0; }
hard() { log "::error::$*"; log "publish: failed — $*"; exit 1; }

in_git_repo() { git rev-parse --is-inside-work-tree >/dev/null 2>&1; }
has_remote() { git remote get-url "$REMOTE" >/dev/null 2>&1; }

# The digest branch is the only ref this script may ever write. 'main'/'master'
# (also as refs/heads/…, origin/main, …) stay human-only: no env override can
# redirect a scheduled run onto an integration branch.
guard_branch() {
  local name="$BRANCH"
  name="${name#refs/heads/}"
  name="${name#refs/remotes/}"
  name="${name#remotes/}"
  name="${name#"$REMOTE"/}"
  case "$name" in
    main|master)
      hard "protected branch '$name' refused (RESEARCH_WATCH_BRANCH='$BRANCH') — digests go to a side branch, never '$name'"
      ;;
  esac
  return 0
}

configure_identity() {
  if [ -z "$(git config --get user.name || true)" ]; then
    git config user.name "isaac-research-watch"
  fi
  if [ -z "$(git config --get user.email || true)" ]; then
    git config user.email "actions@users.noreply.github.com"
  fi
}

setup_worktree() {
  guard_branch
  in_git_repo || hard "not a git repository"
  git check-ref-format "refs/heads/$BRANCH" >/dev/null \
    || hard "invalid digest branch '$BRANCH'"
  case "$BRANCH" in
    refs/*|remotes/*) hard "use a short digest branch name" ;;
  esac
  case "/$DIR/" in
    *"/../"*|*"/./"*|*"//"*|*"/.git/"*)
      hard "RESEARCH_WATCH_DIR must be a relative directory without traversal" ;;
  esac
  case "$DIR" in
    /*) hard "RESEARCH_WATCH_DIR must be relative to the digest worktree" ;;
  esac
  SOURCE_ROOT="$(git rev-parse --show-toplevel)"
  COMMON_DIR="$(git rev-parse --path-format=absolute --git-common-dir)"
  WORKTREE="${WORKTREE:-$COMMON_DIR/research-watch-worktree}"
  # Resolve relative paths once, before running any git -C commands.
  case "$WORKTREE" in
    /*) ;;
    *) WORKTREE="$PWD/$WORKTREE" ;;
  esac
  configure_identity
}

validate_worktree() {
  [ -f "$WORKTREE/.git" ] || hard "'$WORKTREE' is not a linked digest worktree"
  local actual_common actual_root current
  actual_common="$(git -C "$WORKTREE" rev-parse --path-format=absolute --git-common-dir)"
  actual_root="$(git -C "$WORKTREE" rev-parse --show-toplevel)"
  [ "$actual_common" = "$COMMON_DIR" ] || hard "digest worktree belongs to another repository"
  [ "$actual_root" != "$SOURCE_ROOT" ] || hard "digest worktree must differ from the code checkout"
  current="$(git -C "$WORKTREE" symbolic-ref --quiet --short HEAD || true)"
  [ "$current" = "$BRANCH" ] || hard "digest worktree is on '$current', expected '$BRANCH'"
}

prepare() {
  setup_worktree
  local fetched=0 remote_ref="refs/remotes/$REMOTE/$BRANCH" start=HEAD
  if has_remote; then
    # Explicit refspec also works in fresh/single-branch CI checkouts.
    if git fetch --quiet "$REMOTE" "refs/heads/$BRANCH:$remote_ref" 2>/dev/null; then
      fetched=1
      start="$remote_ref"
    else
      log "::warning::prepare: cannot fetch '$REMOTE/$BRANCH' (new branch or unavailable remote); preserving local history"
    fi
  else
    log "prepare: remote '$REMOTE' not configured — local branch '$BRANCH' only"
  fi

  if [ ! -e "$WORKTREE" ]; then
    if git show-ref --verify --quiet "refs/heads/$BRANCH"; then
      git worktree add --quiet "$WORKTREE" "$BRANCH" \
        || hard "cannot attach existing digest branch '$BRANCH'"
    else
      git worktree add --quiet -b "$BRANCH" "$WORKTREE" "$start" \
        || hard "cannot create digest worktree '$WORKTREE'"
    fi
  fi
  validate_worktree

  if [ "$fetched" = "1" ]; then
    if git -C "$WORKTREE" merge-base --is-ancestor "$remote_ref" HEAD; then
      : # Equal or local commits awaiting publication: never reset them.
    elif git -C "$WORKTREE" merge-base --is-ancestor HEAD "$remote_ref"; then
      [ -z "$(git -C "$WORKTREE" status --porcelain)" ] \
        || hard "digest worktree has uncommitted changes; cannot fast-forward"
      git -C "$WORKTREE" merge --quiet --ff-only "$remote_ref" \
        || hard "cannot fast-forward digest branch"
    else
      hard "local and remote digest histories diverged; preserved both for manual reconciliation"
    fi
  fi
  log "prepare: digest worktree '$WORKTREE' on '$BRANCH'; code checkout unchanged"
}

publish() {
  setup_worktree
  if [ ! -e "$WORKTREE" ]; then
    prepare
  fi
  validate_worktree

  # Do not consume code or other work already staged by a caller.
  local staged
  while IFS= read -r -d '' staged; do
    case "$staged" in
      "$DIR"/*) ;;
      *) hard "unrelated staged path '$staged' in digest worktree; index preserved" ;;
    esac
  done < <(git -C "$WORKTREE" diff --cached --name-only -z)

  if [ -d "$WORKTREE/$DIR" ]; then
    git -C "$WORKTREE" --literal-pathspecs add -- "$DIR" || hard "cannot stage digest output"
  elif ! git -C "$WORKTREE" --literal-pathspecs diff --quiet HEAD -- "$DIR"; then
    # Include removal of previously tracked digest files.
    git -C "$WORKTREE" --literal-pathspecs add -u -- "$DIR" || hard "cannot stage digest removals"
  fi

  if git -C "$WORKTREE" diff --cached --quiet; then
    log "publish: no changes — 0 commits"
    # Still retry publication of an earlier commit after a failed push.
  else
    git -C "$WORKTREE" commit --quiet -m "$MESSAGE" || hard "commit failed"
    log "publish: local commit $(git -C "$WORKTREE" rev-parse --short HEAD) on '$BRANCH'"
  fi
  COMMIT="$(git -C "$WORKTREE" rev-parse --short HEAD)"
  if [ "$PUSH" = "0" ]; then
    log "publish: push disabled (RESEARCH_WATCH_PUSH=0) — commit $COMMIT stays local"
    return 0
  fi
  if ! has_remote; then
    log "publish: push skipped — remote '$REMOTE' not configured (commit $COMMIT not published)"
    return 0
  fi

  if git -C "$WORKTREE" push --quiet "$REMOTE" "HEAD:refs/heads/$BRANCH"; then
    log "publish: pushed $COMMIT to $REMOTE/$BRANCH"
  else
    log "::warning::push failed (missing credentials, protected branch or network) — local commit $COMMIT is NOT published; remote stays unchanged"
    return 0
  fi
  maybe_open_pr
  return 0
}

maybe_open_pr() {
  if [ "$OPEN_PR" != "1" ]; then
    return 0
  fi
  token="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
  if ! command -v "$GH_BIN" >/dev/null 2>&1; then
    log "publish: PR skipped — '$GH_BIN' not installed (soft)"
    return 0
  fi
  if [ -z "$token" ]; then
    log "publish: PR skipped — no GH_TOKEN/GITHUB_TOKEN (soft)"
    return 0
  fi
  if "$GH_BIN" pr view "$BRANCH" >/dev/null 2>&1; then
    log "publish: PR for '$BRANCH' already exists"
    return 0
  fi
  if "$GH_BIN" pr create --base main --head "$BRANCH" \
      --title "Research watch digests" \
      --body "Automatische Research-Watch-Digests (Papers, Foren, OSS). Kein Kernel-Code." \
      >/dev/null 2>&1; then
    log "publish: PR opened for '$BRANCH'"
  else
    log "::warning::PR creation failed (permissions/base branch?) — digests are still on '$BRANCH'"
  fi
  return 0
}

case "$MODE" in
  --prepare) prepare ;;
  --publish) publish ;;
  *)
    log "usage: $0 --prepare | --publish"
    exit 2
    ;;
esac
