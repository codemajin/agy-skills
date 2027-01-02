---
name: create-pr-and-review
description: >
  Opens a GitHub Pull Request from an already-pushed branch in agy-skills using
  .github/PULL_REQUEST_TEMPLATE.md, then launches the pr-skill-reviewer subagent
  and reports a concise review summary. Use after pushing a feature, fix, docs, or
  chore branch to create a PR and run automated review, or to re-run automated
  review on a branch that already has an open PR. Does not run git commit or git
  push, does not auto-fix findings or merge PRs, and does not review arbitrary PRs
  unrelated to the current branch (invoke pr-skill-reviewer directly for standalone
  PR reviews, review-repo-skill for local skill audits, or effective-skills for
  authoring skills).
---

# create-pr-and-review

End-to-end workflow for opening a GitHub Pull Request from a pushed branch in `agy-skills` and running an independent automated review via the `pr-skill-reviewer` subagent.

## Parameters

Read optional parameters from the user's request in plain text (never rely on shell argument substitution). Use these defaults when not specified:

- **Base branch**: `main`
- **Draft mode**: Follow explicit user intent (`Draft` or `Ready`); if unspecified, ask in the Step 3 confirmation gate.
- **Review mode**: `post` (posts review comments to GitHub). Use `dry-run` when the user asks not to post to GitHub.
- **Review scope**: `auto` (lets `pr-skill-reviewer` pick `full` vs. `lightweight`). Override with `full` or `lightweight` if requested.

## Pitfalls

- **Never run `git commit` or `git push`**: This skill assumes the branch is already pushed. If the branch has no remote tracking branch or has unpushed commits, stop and print the exact `git push -u origin <branch>` command for the user.
- **Avoid deprecated GraphQL fields in `gh`**: Always pass `--json <fields>` to `gh pr list` and `gh pr view` (bare commands fail on older `gh` CLI builds due to GitHub's Projects classic deprecation).
- **Use `--body-file -` for multi-line PR bodies**: Never pass escaped `\n` strings to `--body`. Pipe the body via a single-quoted heredoc (`<<'EOF'`) so newlines, quotes, and Markdown backticks stay intact.
- **Sandbox discipline**: Run local `git` commands in the default sandbox first. Use `BypassSandbox: true` only for `gh` commands that require network access or GitHub CLI credentials.
- **Never fabricate verification results**: Populate `Verification & Results` and `Checklist` strictly from actually observed command outputs; mark any unrun check explicitly rather than checking its box.
- **User instructions override template defaults**: Prioritize explicit user requests (title, base branch, issue links, Draft/Ready status, or reviewer notes) over `.github/PULL_REQUEST_TEMPLATE.md` boilerplate.

## Workflow

### 1. Pre-flight Checks

Run local branch and sync checks first:

```bash
git branch --show-current
git status --porcelain
git rev-parse --abbrev-ref --symbolic-full-name @{u}
git rev-list --left-right --count @{u}...HEAD
```

Evaluate each guardrail before continuing:

1. **Block on base branch**: If the current branch is `main` (or matches the target base branch), stop immediately and ask the user to switch to a feature/chore/fix branch.
2. **Warn on uncommitted changes**: If `git status --porcelain` is non-empty, list the dirty paths and ask the user whether to proceed with only the already-pushed commits or stop so they can commit and push first.
3. **Require pushed remote branch**: If `@{u}` is missing or the ahead count (right column of `git rev-list --left-right --count @{u}...HEAD`) is greater than `0`, stop and instruct the user to run `git push -u origin <branch>` (or `git push`). Do not push automatically.
4. **Check GitHub CLI auth and existing PR**:
   ```bash
   gh auth status
   gh pr list --head <branch> --state open --json number,url,title,isDraft,baseRefName
   ```
   - If `gh auth status` fails, stop and instruct the user to authenticate (`gh auth login`).
   - If an open PR already exists for `<branch>`, record its `number`, `url`, `title`, and `isDraft` status, skip Step 2, and go to Step 3 (Reuse Path).

**Done when**: Current branch is not the base branch, remote tracking branch is up to date with `HEAD`, `gh` auth succeeds, and the new-PR vs. existing-PR path is determined.

### 2. Collect Diff & Draft PR *(Skip if Reusing an Existing PR)*

Read `.github/PULL_REQUEST_TEMPLATE.md`, then inspect commits and diffs against the base branch:

```bash
BASE=$(git rev-parse --verify "origin/<base>" >/dev/null 2>&1 && echo "origin/<base>" || echo "<base>")
git log --oneline "$BASE..HEAD"
git diff --stat "$BASE...HEAD"
```

Read detailed diffs (`git diff "$BASE...HEAD"`) as needed to draft:

- **PR title**: Concise Conventional-Commits style title matching the branch scope (for example `chore: add create-pr-and-review internal skill`).
- **PR body**: Populate every section of `.github/PULL_REQUEST_TEMPLATE.md`:
  - `Summary / Motivation` and `Key Changes` from the commits and diff.
  - `Related Issue(s)` using `Closes #<n>` / `Refs #<n>` when an issue number is provided by the user or present in commits/branch name (omit or write `N/A` if none).
  - `Verification & Results` and `Checklist` using only verified outcomes from the current session (never check unverified items).
  - `Notes for Reviewers (Optional)` with any trade-offs or review focus areas.

**Done when**: Proposed PR title and complete template-compliant PR body are drafted.

### 3. Confirmation Gate & Create (or Reuse) PR

Creating a GitHub PR or posting a review comment is an external side effect. Require explicit user confirmation before executing.

- **Non-interactive / subagent runs**: If user confirmation is unavailable:
  - **Create Path**: Return the drafted title, target base/head, Draft/Ready recommendation, and full PR body, then stop without calling `gh pr create`.
  - **Reuse Path**: Unless the caller explicitly requested posting a review, fall back to `dry-run` (or stop without posting) rather than invoking `pr-skill-reviewer` in `post` mode.

#### Create Path (No Existing Open PR)

1. Present the exact plan to the user:
   - **Title**
   - **Branches**: `<branch>` -> `<base>`
   - **Status**: `Draft` or `Ready for review`
   - **Review mode**: `post` or `dry-run` (and scope)
   - **Body**: Full drafted Markdown body
2. Ask the user to confirm via `ask_question` (or direct confirmation). If Draft vs. Ready was not specified earlier, include options to create as Ready, create as Draft, or cancel/edit.
3. Only after approval, create the PR (single-quote `--title` or safely escape shell metacharacters so backticks or `$` in a title are not expanded):
   ```bash
   gh pr create --base <base> --head <branch> --title '<title>' [--draft] --body-file - <<'EOF'
   <pr_body>
   EOF
   ```
4. Capture the created PR URL and number from the command output (or confirm with `gh pr list --head <branch> --state open --json number,url`).

#### Reuse Path (Existing Open PR Found in Step 1)

1. Inform the user that open PR `#<number>` (`<url>`, `<title>`) already exists for `<branch>`, so PR creation is skipped.
2. Confirm proceeding to `pr-skill-reviewer` with the selected `mode` (`post` or `dry-run`) unless the user already explicitly requested re-running the review.

**Done when**: A confirmed open PR number and URL are ready for review.

### 4. Invoke Automated Review (`pr-skill-reviewer`)

Resolve `<owner>/<repo>` if not already known from the PR URL:

```bash
gh repo view --json nameWithOwner --jq .nameWithOwner
```

Launch the `pr-skill-reviewer` subagent via `invoke_subagent`:

- `TypeName`: `"pr-skill-reviewer"`
- `Role`: `"PR Skill Reviewer"`
- `Prompt`: Pass the exact parameters expected by `.agents/agents/pr-skill-reviewer.md`:
  - **PR**: `#<number>` and full `<url>`
  - **Repository**: `<owner>/<repo>`
  - **Mode**: `post` or `dry-run`
  - **Scope**: `auto`, `full`, or `lightweight`

Do not poll in a loop; end the turn if needed and wait for the subagent's completion notification.

**Done when**: `pr-skill-reviewer` returns its verdict, finding counts, and posting (or dry-run) result.

### 5. Report Final Summary

Present a concise summary to the user containing:

- **PR**: `#<number>` — `<url>` (`Created` or `Reused`, `Draft` or `Ready`)
- **Review Mode, Trust & Classification**: `post` or `dry-run`; Author Trust (`Self` / `Team` / `External`); active change categories, touched skill directories (if any), **Applied Perspectives**, and subagent execution mode (`parallel` / `fallback-sequential` / `lightweight-skipped`)
- **Verdict**: `Approve` | `Approve with minor fixes` | `Request changes` | `Unable to judge`
- **Findings**: `Critical: <n>`, `High: <n>`, `Medium: <n>`, `Low: <n>` (`Blocking: <n>`)
- **Review Result**: Posted review URL (if `post`), duplicate-commit skip notice, or dry-run payload summary
- **Recommended Next Steps**: Concrete follow-up based on the verdict (for example: address blocking findings and re-push, mark Draft PR ready for review, or proceed to human review/merge).

**Done when**: All summary fields and actionable next steps are delivered to the user.
