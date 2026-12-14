# Personal fork: agent workflow

`origin` is `simon-ami/ardia`. `upstream` is `mantrakp04/ardia`.
Use task branches in this checkout. Preserve unrelated work. Do not use worktrees or subagents.
Run tools, dependency installs, builds, checks, installation, and cleanup yourself. T3 buttons are optional.
Use the existing build locks. Keep test instances hidden and use scratch data.

Local commits are authorized. Wait for the user's required manual tests before committing.
Ask before pushing, opening PRs, or removing custom feature code. Reuse approval already given for this task.
Do not publish releases or deploy sites. Keep the official app and its profile unchanged.
Write brief reports and collaboration text in roughly 80% ASD-STE100. State both what changed and how.
For copies, name what stays shared and what becomes independent.

## Start any task

1. Check Git status. Run `python3 scripts/personal/status.py` to compare candidate and installed build records
   with current sources. An older unrecorded build needs one full recorded build, not another profile migration.
2. Read [the ledger](custom-features.md). Load feature records relevant to the task; review all active records
   for an upstream update. Use source diffs and relevant PR metadata to narrow investigation.
3. Select the change and check engine availability before spending time on implementation or building.
   Do not replace a missing engine with an older one or start a full Chromium build without discussing its cost.
4. Decide the smallest useful checks and whether the user needs a manual test. Do not repeat setup checks
   whose inputs and behavior are unchanged.

## Upstream update

**Stay on React Native.** Do not merge releases that move the Mac app to GPUI/Rust (`v0.2.51` and later).
The fork takes security and engine fixes only; revisit the migration only when the owner asks.

### Security-update fast path (React Native / Chromium engine)

1. When the user asks to check for or apply a security update, run `python3 scripts/personal/security-update.py check` first. It is read-only and checks the newest published stable `vX.Y.Z` release against three gates: pure engine/security `scope` (no GPUI/Rust or UI/custom-feature changes), zero-conflict `merge`, and a downloadable macOS `prebuilt_engine` asset.
   It also compares the engine pins on `HEAD` (`engine/patches/build/helium-pins.ini`) with the latest stable Chromium and the latest `imputnet/helium-chromium` release, so engine lag is reported even when the fork itself is up to date. `engine_security_only` shows a newer patch in the same milestone (security fixes only); `engine_security_fixes` sums the Chrome Releases "security fixes" counts of later stable milestones.
2. Report the script output first (status, target tag/commit, Chromium version, the `engine_*` lag lines, gate results, any newly added upstream workflows, and recommendations). Do not start fixing blockers, resolving conflicts, building, installing, or pushing automatically; ask the user how to proceed first.
3. Once the user approves an eligible update, run `python3 scripts/personal/security-update.py apply` to merge onto `update/upstream-<version>` and run the personal unit tests, then proceed with local build/sign/install and PR delivery. After pushing, run `python3 scripts/personal/security-update.py disable-upstream-workflows` if the release added new upstream workflows.

### Full upstream update

1. Fetch release metadata and refs. Select the newest published stable release by version order.
   Do not use nightlies or `main` unless the user explicitly requests them.
   Resolve the tag to a full commit; record both. Ask if release order is ambiguous.
2. Compare the target with the fork and active feature requirements. Check relevant upstream code and PRs
   for merged or alternative implementations. Search by behavior, not only titles.
   Untouched code and unrelated PRs do not require exhaustive rereading.
   Prefer upstream when it provides the same value or more. For partial coverage, use upstream as the base
   and adapt only the missing behavior or styling when practical. Prepare that variant for the user to test
   before finalizing replacements or retiring custom features.
3. Merge on an update branch. Keep newer fork commits. Resolve mechanical conflicts yourself.
   Ask when a conflict changes intended behavior. Ask before removing custom code, even if upstream replaces it.
4. Follow the checks and delivery rules below. No new release means report that no update is needed.

## A specific upstream PR or branch

1. Read the PR, changes, checks, and dependencies. Fetch its exact head and record the PR URL and full commit.
   For a branch, identify the requested change and its base. Do not merge an entire contributor branch blindly.
2. Check whether the fork already has equivalent changes. Identify dependencies outside the requested change,
   including engine changes. Explain material differences or extra scope before proceeding.
3. Select the focused commits, or port the change when their context does not fit. Keep provenance and explain
   significant adaptations. Preserve author attribution. Resolve routine compatibility changes yourself.
4. Add an individual ledger record in the ledger's compact format. Follow normal checks, manual tests, and delivery.
   Do not open a duplicate upstream PR for someone else's existing contribution.

## A new feature or adjustment

1. Check current behavior and upstream's open, merged, and relevant closed PRs for the requested outcome.
2. If an existing solution fits, link it and explain differences before using it. Ask only if the choice changes
   required behavior or scope. Otherwise implement the feature or adjustment on a task branch.
3. Check the changed behavior, request a focused manual test if needed, and rewrite its current ledger record.
   Follow the ledger's maintenance format; do not append a build/install history.

## Check and build in proportion

| Change | Local checks |
| --- | --- |
| Documentation only | Review links and instructions; no app build or signing. |
| JS or UI | Affected tests and typecheck. Use Metro with compatible Debug during iteration if useful. |
| Native app code or dependencies | Native compilation, affected tests, and hidden app exercise. |
| Broad upstream or engine update | Review affected customizations, matching engine, broader regression checks. |
| Signing, storage, profile formats, or lifecycle scripts | Relevant failure, persistence, backup, and rollback checks. |
| CLI only | CLI checks; reuse the unchanged app binary when possible. |

Follow this workflow and [the repository testing policy](testing.md#whats-kept-and-why) when choosing checks.
Do not invoke a separate testing skill unless the user explicitly asks. Prefer existing app exercises and affected
regression tests. Add tests for data loss, privacy, integration boundaries, or a demonstrated regression that is
hard to catch by eye. Do not add tests that only restate implementation details or visual constants.
For small UI changes, a hidden scratch launch plus the user's manual interaction and appearance check is sufficient
alongside typecheck and affected existing tests. Automate repeated E2E checks when their value justifies upkeep.
Use golden fixtures only with independently reviewed expected results; never accept regenerated output blindly.

Run the required full CI on the PR. Do not duplicate it locally for small changes.
Use a local full suite when broad or risky changes justify catching regressions before manual testing.
Run performance checks only for relevant changes or a measured regression. After a fix, rerun the failed area;
passing checks stay valid until their relevant inputs change.

Install dependencies only when manifests, lockfiles, native integration, or missing dependencies require it.
Use `scripts/agent/locked pod` for dependency installation. Prefer the pinned package manager.
Debug is an iteration tool, not a mandatory step before every Release. Native changes need recompilation,
which can be the Release build when that is the shortest useful route.

## Deliver the complete personal app

1. Run available source-level checks before building. Run `python3 scripts/personal/build-app.py`.
   It prepares the matching engine, reuses a recorded unchanged
   Release or builds one, prepares the matching CLI without activating it, and signs the candidate with
   the existing personal signing certificate. During an uncommitted update merge, it matches the staged engine tree;
   unstaged or untracked engine files block prebuilt lookup. It bundles JavaScript; the delivered app never depends on Metro.
   If needed, request the signing keychain or `.p12` encryption password (saved in the user's Bitwarden Login item, not the Base64 `.p12` file text) through the private secret tool, and never put it in logs, arguments, Git, or a persistent script. Use one private password file within the task, remove that temporary file when done, and if a one-shot secret file expires during a long Release compile, finish with `--sign-only` without rebuilding.
2. Run the relevant automated checks and a hidden scratch launch. Check the new signed build record and
   any affected personal-build invariants. Read [personal-app.md](personal-app.md) for storage details.
   `--sign-only` is only for a recorded build whose inputs and program files still match.
   After candidate tests, unregister that build with `lsregister -u` and register the installed personal app
   with `lsregister -f`, unless installing immediately. Do not leave build copies as browser-handler candidates.
3. Give the user only the required manual steps and expected results. Use a scratch profile for candidate tests.
   If real-profile behavior needs validation, install with a backup first and test it there. Never run the build
   and installed app against the personal profile at the same time. Do not launch a candidate on real data
   before taking a backup. The official profile is never the routine test source.
4. Let the user keep using the installed app during preparation. Ask the user to quit it only for installation.
   Run `python3 scripts/personal/install-app.py` once checks allow installation. It validates the recorded
   candidate, snapshots the personal profile and preferences, preserves the current app and CLI reference,
   and installs the paired app and CLI. Do not rebuild a tested candidate just to install it.
   After activating a changed CLI, follow the installed agent-skill check below.
5. Confirm the required user checks. Keep test/build/install evidence in the task report, PR, and local update
   records. Update feature requirements and open limits, not their work history. Then commit locally.
   Ask for publication approval if it has not already been given.

Do not repeat certificate creation, Bitwarden backup setup, official-profile migration, userscript installation,
CLI command setup, or default-browser selection for normal updates. Preserve the existing personal profile.
Script source files stay shared; update an installed userscript only when its source actually changes.

## Installed agent skills

The personal build fetches the macOS CLI artifact pinned in `apps/browser/official-plugins.json`,
checks its SHA-256, and applies the isolation changes in `scripts/personal/prepare-cli.py`.
For each pin change, check the upstream launcher, profile and endpoint selection, Keychain service,
CLI state, helper installation paths, and bundled skill examples. A missing artifact or changed
isolation patch blocks activation. Keep the app and CLI paired through the signed build record.

For upstream or CLI updates, update the Ardia skill only in `~/.config/magpie/library/skills`
(`~/.config/magpie/library/skills/ardia`). Magpie makes it available to the actual agents, so do not
update individual agent skill directories (`~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills`,
etc.) directly or run `skills refresh` against them. Because the personal CLI command is
`ardia-personal` rather than upstream `ardia`, every upstream skill update must be adapted: keep the
skill name `ardia`, but rewrite CLI invocations and tool permissions to `ardia-personal`.
`prepare-cli.py` writes the adapted `SKILL.md` to `apps/browser/build-personal-cli/current/skill/SKILL.md`;
also rewrite any accompanying `references/*.md` files to use `ardia-personal`. Compare the Magpie
skill with the prepared personal bundle before activation, update it after activation, and back up
and preserve local changes.

## Fork CI

Require the `checks` summary from [CI](../.github/workflows/ci.yml) on PRs to `main`. Linux runners
parallelize browser unit tests, typechecks, and the macOS JavaScript bundle. The macOS runner tests
native packages. Build, sign, and install Ardia Personal locally.

Disable workflows in the fork with `gh workflow disable <file> -R simon-ami/ardia`. Keep the upstream
workflow files for clean merges. Disable the duplicate Checks workflow, Android, iOS, Linux, Windows,
and Windows engine inputs. The personal app runs on Mac, and some other jobs need upstream engine assets
the fork cannot fetch. Disable Deploy and release workflows because the fork ships locally. Disable CLA,
Linked issue, Vouch, and Vouch manage for the personal fork. Leave scheduled Caches off unless needed.
Check for new workflows after each upstream merge with `gh workflow list --all -R simon-ami/ardia`.

## GitHub and rollback

Prepare a fork integration PR for protected `main`. For a useful new product change, also prepare a focused
upstream contribution. Exclude personal tooling, branding, workflow files, and sync merges from upstream PRs.
Before publication, show the destination, scope, checks, and draft title and description. Ask once.
For fork PRs, pass `simon-ami/ardia` explicitly as the target repository and verify the base branch.
Use a PR creation tool that accepts the repository. T3's `pull_request_create` infers the repository
and can choose `upstream` even after pushing to `origin`.
For the fork, include push, PR creation, and merge in one approval request.
If an upstream issue is required, include its draft in that approval. Fork issues are currently disabled.
Monitor checks through T3 when merging is pending. Do not call an update integrated until the PR is merged.
After merge, fast-forward local `main`; no rebuild is needed if program inputs are unchanged.

If a deployed update fails, stop and inspect. Do not silently downgrade a potentially migrated profile.
On user request, stop the personal app, preserve the failed current state, and restore the app, profile,
preferences, and CLI reference from the same update snapshot. Restoring only an old executable is insufficient.
Snapshots and the original migration backup stay private and out of Git. Never delete the original migration backup automatically; after each successful install, `install-app.py` keeps the 3 newest installed update snapshots plus any failed or incomplete snapshots and prunes older installed ones.

## Maintenance and update record

Preserve README fork notice `2286d63b`, PR CI workflow `84beb05f`, and the personal-build feature record.
Starting point after setup: fork `main` at `9d18a24e`.
The installed update targets `v0.2.49`, commit `2763e843ef099bfe511a3278ace3142fe7924e13`.
The signed app uses Chromium `158.0.8127.88`, engine tree `ec8b1f6a18488d7f85fff5fa6b7265cf349abffa`.
The paired CLI and managed skill use upstream `0.7.0` through `ardia-personal`. All eight custom features remain active.
Workspace and desktop typechecks, desktop graph/host checks, focused browser checks, portable package/Mac checks,
personal engine/lifecycle/path checks, signature verification, and a hidden candidate launch passed.
Installation snapshot: `20261127-173559-c63bb3ad`.
The user accepted the installed update and requested manual checks: profile/logins, Control-Tab previews,
Unload Tab with reload on selection, and cross-section close MRU. Optional CLI and extended feature checks remain unconfirmed.
