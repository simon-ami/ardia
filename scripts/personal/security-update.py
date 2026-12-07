import argparse
import configparser
import json
import os
from pathlib import Path
import re
import subprocess
import sys

UPSTREAM_REPO = "mantrakp04/ardia"
FORK_REPO = "simon-ami/ardia"
FORK_ACTIVE_WORKFLOW = ".github/workflows/ci.yml"
PBXPROJ_PATH = "apps/browser/macos/Ardia.xcodeproj/project.pbxproj"
ALLOWED_PREFIXES = (
    "engine/",
    "packages/ardiacore/",
    "scripts/engine/",
    "scripts/ci/",
    "scripts/windows/engine/",
    "docs/",
    ".github/workflows/",
)
GPUI_PREFIXES = (
    "crates/",
    "apps/desktop/src-tauri/",
    "apps/gpui/",
)
GPUI_FILES = (
    "Cargo.toml",
    "Cargo.lock",
)
STABLE_TAG_PATTERN = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
PBXPROJ_VERSION_LINE = re.compile(r"^[+-]\s*(MARKETING_VERSION|CURRENT_PROJECT_VERSION)\s*=\s*[^;]+;\s*$")


def run_cmd(args, cwd=None, check=True, timeout=60, env=None):
    return subprocess.run(
        [str(arg) for arg in args],
        cwd=cwd,
        check=check,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def parse_stable_version(tag):
    match = STABLE_TAG_PATTERN.fullmatch(tag.strip())
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


def select_latest_stable_tag(tags):
    candidates = []
    for tag in tags:
        parsed = parse_stable_version(tag)
        if parsed is not None:
            candidates.append((parsed, tag.strip()))
    if not candidates:
        return None
    candidates.sort()
    return candidates[-1][1]


def pbxproj_diff_is_version_only(diff_text):
    changed_lines = []
    for line in diff_text.splitlines():
        if line.startswith("+++ ") or line.startswith("--- "):
            continue
        if line.startswith("+") or line.startswith("-"):
            changed_lines.append(line)
    if not changed_lines:
        return False
    return all(PBXPROJ_VERSION_LINE.fullmatch(line) is not None for line in changed_lines)


def evaluate_scope(changed_files, pbxproj_diff=""):
    out_of_scope = []
    gpui_files = []
    pbxproj_version_only = None
    workflows = []
    for path in changed_files:
        if path.startswith(".github/workflows/"):
            workflows.append(path)
        if path.startswith(ALLOWED_PREFIXES):
            continue
        if path == PBXPROJ_PATH:
            pbxproj_version_only = pbxproj_diff_is_version_only(pbxproj_diff)
            if pbxproj_version_only:
                continue
        out_of_scope.append(path)
        if path.startswith(GPUI_PREFIXES) or path in GPUI_FILES:
            gpui_files.append(path)
    return {
        "ok": len(out_of_scope) == 0,
        "out_of_scope_files": sorted(out_of_scope),
        "gpui_files": sorted(gpui_files),
        "pbxproj_version_only": pbxproj_version_only,
        "changed_workflows": sorted(workflows),
    }


def parse_chromium_version(ini_text):
    parser = configparser.ConfigParser()
    parser.read_string(ini_text)
    if parser.has_option("chromium", "version"):
        return parser.get("chromium", "version").strip()
    return None


def find_prebuilt_engine_row(tsv_text, engine_key):
    for raw_line in tsv_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 3 and parts[0] == engine_key:
            return parts[1], parts[2]
    return None


def parse_merge_tree_conflicts(stdout_text):
    lines = stdout_text.splitlines()
    if len(lines) <= 1:
        return []
    conflicts = []
    for line in lines[1:]:
        if line == "":
            break
        conflicts.append(line)
    return sorted(set(conflicts))


def current_upstream_tag(repo):
    result = run_cmd(["git", "-C", repo, "tag", "--merged", "HEAD", "--list", "v*"])
    return select_latest_stable_tag(result.stdout.splitlines())


def fetch_latest_upstream_release(upstream_repo):
    result = run_cmd([
        "gh", "release", "list",
        "--repo", upstream_repo,
        "--exclude-pre-releases",
        "--limit", "30",
        "--json", "tagName,isDraft,isPrerelease,publishedAt,name",
    ])
    releases = json.loads(result.stdout)
    stable = []
    for release in releases:
        if release.get("isDraft") or release.get("isPrerelease"):
            continue
        version = parse_stable_version(release.get("tagName", ""))
        if version is not None:
            stable.append((version, release))
    if not stable:
        return None
    stable.sort(key=lambda item: item[0])
    return stable[-1][1]


def fetch_release_metadata(upstream_repo, tag):
    result = run_cmd([
        "gh", "release", "view", tag,
        "--repo", upstream_repo,
        "--json", "tagName,name,publishedAt,url,body",
    ])
    return json.loads(result.stdout)


def fetch_upstream_tag(repo, upstream_remote, tag):
    run_cmd(["git", "-C", repo, "fetch", upstream_remote, "tag", tag, "--no-tags"], timeout=120)
    return run_cmd(["git", "-C", repo, "rev-parse", f"{tag}^{{commit}}"]).stdout.strip()


def check_prebuilt_asset(upstream_repo, engine_tag, engine_key):
    expected_asset = f"ArdiaCore-{engine_key[:12]}.tar.xz"
    result = run_cmd(
        ["gh", "release", "view", engine_tag, "--repo", upstream_repo, "--json", "assets,url"],
        check=False,
    )
    if result.returncode != 0:
        return {
            "ok": False,
            "expected_asset": expected_asset,
            "error": (result.stderr or result.stdout).strip(),
        }
    payload = json.loads(result.stdout)
    asset_names = [asset.get("name", "") for asset in payload.get("assets", [])]
    return {
        "ok": expected_asset in asset_names,
        "expected_asset": expected_asset,
        "release_url": payload.get("url"),
        "available_assets": asset_names,
    }


def check_security_update(repo, target_tag=None, upstream_remote="upstream", upstream_repo=UPSTREAM_REPO):
    current_tag = current_upstream_tag(repo)
    if current_tag is None:
        return {
            "status": "blocked",
            "error": "No merged stable vX.Y.Z upstream tag found in HEAD",
            "recommendations": ["Inspect git history and pass the baseline tag manually before updating."],
        }
    if target_tag is None:
        release = fetch_latest_upstream_release(upstream_repo)
        if release is None:
            return {
                "status": "blocked",
                "current_tag": current_tag,
                "error": f"No published stable vX.Y.Z release found in {upstream_repo}",
                "recommendations": ["Verify GitHub CLI authentication and upstream releases."],
            }
        target_tag = release["tagName"]
    if parse_stable_version(target_tag) is None:
        return {
            "status": "blocked",
            "current_tag": current_tag,
            "target_tag": target_tag,
            "error": f"Target tag {target_tag} is not a stable vX.Y.Z release tag",
            "recommendations": ["Select a published stable vX.Y.Z release tag."],
        }
    if parse_stable_version(target_tag) <= parse_stable_version(current_tag):
        return {
            "status": "up_to_date",
            "current_tag": current_tag,
            "target_tag": target_tag,
            "recommendations": [f"Fork already includes {current_tag}; no security update is needed."],
        }
    target_commit = fetch_upstream_tag(repo, upstream_remote, target_tag)
    release_meta = fetch_release_metadata(upstream_repo, target_tag)
    changed_files = [
        line for line in run_cmd(["git", "-C", repo, "diff", "--name-only", f"{current_tag}..{target_tag}"]).stdout.splitlines()
        if line
    ]
    added_files = [
        line for line in run_cmd(["git", "-C", repo, "diff", "--name-only", "--diff-filter=A", f"{current_tag}..{target_tag}"]).stdout.splitlines()
        if line
    ]
    new_workflows = sorted(path for path in added_files if path.startswith(".github/workflows/"))
    pbxproj_diff = ""
    if PBXPROJ_PATH in changed_files:
        pbxproj_diff = run_cmd(["git", "-C", repo, "diff", f"{current_tag}..{target_tag}", "--", PBXPROJ_PATH]).stdout
    scope_gate = evaluate_scope(changed_files, pbxproj_diff)
    merge_result = run_cmd(["git", "-C", repo, "merge-tree", "--write-tree", "--name-only", "HEAD", target_tag], check=False)
    merge_conflicts = [] if merge_result.returncode == 0 else parse_merge_tree_conflicts(merge_result.stdout)
    merge_gate = {
        "ok": merge_result.returncode == 0,
        "conflicts": merge_conflicts,
    }
    engine_key = run_cmd(["bash", repo / "engine/engine-key.sh", "--platform", "macos", target_tag], cwd=repo).stdout.strip()
    tsv_text = run_cmd(["git", "-C", repo, "show", f"{target_tag}:packages/ardiacore/prebuilt-engines.tsv"]).stdout
    engine_row = find_prebuilt_engine_row(tsv_text, engine_key)
    if engine_row is None:
        prebuilt_gate = {
            "ok": False,
            "engine_key": engine_key,
            "engine_tag": None,
            "error": "No matching macOS engine key in packages/ardiacore/prebuilt-engines.tsv",
        }
    else:
        engine_tag, engine_sha256 = engine_row
        asset_check = check_prebuilt_asset(upstream_repo, engine_tag, engine_key)
        prebuilt_gate = {
            "ok": asset_check["ok"],
            "engine_key": engine_key,
            "engine_tag": engine_tag,
            "engine_sha256": engine_sha256,
            "expected_asset": asset_check["expected_asset"],
            "release_url": asset_check.get("release_url"),
            "error": asset_check.get("error"),
        }
    ini_result = run_cmd(["git", "-C", repo, "show", f"{target_tag}:engine/patches/build/helium-pins.ini"], check=False)
    chromium_version = parse_chromium_version(ini_result.stdout) if ini_result.returncode == 0 else None
    eligible = scope_gate["ok"] and merge_gate["ok"] and prebuilt_gate["ok"]
    recommendations = []
    if eligible:
        recommendations.append(
            f"Run `python3 scripts/personal/security-update.py apply --target {target_tag}` to merge onto a task branch and run personal checks."
        )
        if new_workflows:
            recommendations.append(
                "After pushing the update branch, run `python3 scripts/personal/security-update.py disable-upstream-workflows` so newly added upstream workflows stay disabled on simon-ami/ardia."
            )
    else:
        if not scope_gate["ok"]:
            if scope_gate["gpui_files"]:
                recommendations.append(
                    "Target release introduces GPUI/Rust changes; do not auto-merge. Decide whether to stay on the React Native branch or plan a full migration."
                )
            else:
                recommendations.append(
                    "Target release touches files outside the pure engine/security allowlist; review the diff and custom feature ledger with the user before merging."
                )
        if not merge_gate["ok"]:
            recommendations.append(
                "Merge conflicts detected; do not auto-merge. Inspect conflicting files and ask the user how to resolve them."
            )
        if not prebuilt_gate["ok"]:
            recommendations.append(
                "No downloadable prebuilt macOS engine matches this release; do not start a local Chromium build without explicit user approval."
            )
    return {
        "status": "eligible" if eligible else "blocked",
        "current_tag": current_tag,
        "target_tag": target_tag,
        "target_commit": target_commit,
        "release_name": release_meta.get("name"),
        "release_url": release_meta.get("url"),
        "published_at": release_meta.get("publishedAt"),
        "chromium_version": chromium_version,
        "changed_file_count": len(changed_files),
        "changed_files": changed_files,
        "new_workflows": new_workflows,
        "gates": {
            "scope": scope_gate,
            "merge": merge_gate,
            "prebuilt_engine": prebuilt_gate,
        },
        "recommendations": recommendations,
    }


def dirty_paths_overlapping(repo, changed_files):
    staged = [line for line in run_cmd(["git", "-C", repo, "diff", "--cached", "--name-only"]).stdout.splitlines() if line]
    porcelain = run_cmd(["git", "-C", repo, "status", "--porcelain=v1", "-z"]).stdout
    dirty = set()
    for entry in porcelain.split("\0"):
        if len(entry) >= 4:
            dirty.add(entry[3:])
    changed_set = set(changed_files)
    return staged, sorted(dirty & changed_set)


def apply_security_update(repo, target_tag=None, branch=None, skip_tests=False, upstream_remote="upstream", upstream_repo=UPSTREAM_REPO):
    report = check_security_update(repo, target_tag=target_tag, upstream_remote=upstream_remote, upstream_repo=upstream_repo)
    if report["status"] != "eligible":
        return {"applied": False, "report": report}
    staged, overlap = dirty_paths_overlapping(repo, report["changed_files"])
    if staged or overlap:
        report["status"] = "blocked"
        report["apply_blockers"] = {
            "staged_files": staged,
            "overlapping_dirty_files": overlap,
        }
        report["recommendations"] = [
            "Clear staged changes or overlapping working-tree edits before merging the security update."
        ]
        return {"applied": False, "report": report}
    resolved_tag = report["target_tag"]
    target_branch = branch or f"update/upstream-{resolved_tag.lstrip('v')}"
    current_branch = run_cmd(["git", "-C", repo, "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    if current_branch != target_branch:
        branch_exists = run_cmd(["git", "-C", repo, "show-ref", "--verify", "--quiet", f"refs/heads/{target_branch}"], check=False).returncode == 0
        if branch_exists:
            run_cmd(["git", "-C", repo, "switch", target_branch])
        else:
            run_cmd(["git", "-C", repo, "switch", "-c", target_branch])
    run_cmd(["git", "-C", repo, "merge", "--no-ff", "--no-edit", resolved_tag])
    merge_commit = run_cmd(["git", "-C", repo, "rev-parse", "HEAD"]).stdout.strip()
    tests_result = None
    if not skip_tests:
        env = {**os.environ, "TMPDIR": "/tmp"}
        test_proc = run_cmd(
            ["node", "--test", "scripts/personal/engine.test.mjs", "scripts/personal/paths.test.mjs", "scripts/personal/lifecycle.test.mjs"],
            cwd=repo,
            check=False,
            timeout=180,
            env=env,
        )
        tests_result = {
            "ok": test_proc.returncode == 0,
            "returncode": test_proc.returncode,
            "stdout": test_proc.stdout.strip(),
            "stderr": test_proc.stderr.strip(),
        }
    return {
        "applied": True,
        "branch": target_branch,
        "merge_commit": merge_commit,
        "tests": tests_result,
        "report": report,
        "next_steps": [
            "Build and locally sign: python3 scripts/personal/build-app.py",
            "Quit Ardia Personal and install with snapshot: python3 scripts/personal/install-app.py",
            f"Ask user before pushing {target_branch}, opening PR to simon-ami/ardia, disabling any new upstream workflows, and merging.",
        ],
    }


def disable_upstream_workflows(fork_repo=FORK_REPO, keep_path=FORK_ACTIVE_WORKFLOW):
    result = run_cmd([
        "gh", "api", f"repos/{fork_repo}/actions/workflows",
        "--paginate",
        "--jq", ".workflows[] | [.id, .name, .path, .state] | @tsv",
    ])
    kept = []
    disabled = []
    already_disabled = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        workflow_id, name, path, state = line.split("\t", 3)
        entry = {"id": int(workflow_id), "name": name, "path": path, "state": state}
        if path == keep_path:
            kept.append(entry)
            continue
        if state == "active":
            run_cmd(["gh", "workflow", "disable", workflow_id, "--repo", fork_repo])
            entry["state"] = "disabled_manually"
            disabled.append(entry)
        else:
            already_disabled.append(entry)
    return {
        "fork_repo": fork_repo,
        "kept": kept,
        "disabled": disabled,
        "already_disabled": already_disabled,
    }


def format_report(payload):
    if "applied" in payload:
        report = payload["report"]
    else:
        report = payload
    lines = [f"status: {report['status']}"]
    if report.get("current_tag"):
        lines.append(f"current: {report['current_tag']}")
    if report.get("target_tag"):
        target_line = f"target: {report['target_tag']}"
        if report.get("target_commit"):
            target_line += f" ({report['target_commit'][:12]})"
        lines.append(target_line)
    if report.get("chromium_version"):
        lines.append(f"chromium: {report['chromium_version']}")
    if report.get("release_url"):
        lines.append(f"release: {report['release_url']}")
    if report.get("error"):
        lines.append(f"error: {report['error']}")
    gates = report.get("gates")
    if gates:
        scope = gates["scope"]
        merge = gates["merge"]
        prebuilt = gates["prebuilt_engine"]
        lines.append(f"gate scope: {'PASS' if scope['ok'] else 'FAIL'} ({report.get('changed_file_count', 0)} files)")
        if scope["out_of_scope_files"]:
            lines.append("  out_of_scope: " + ", ".join(scope["out_of_scope_files"][:10]))
        if scope["gpui_files"]:
            lines.append("  gpui_files: " + ", ".join(scope["gpui_files"][:10]))
        lines.append(f"gate merge: {'PASS' if merge['ok'] else 'FAIL'}")
        if merge["conflicts"]:
            lines.append("  conflicts: " + ", ".join(merge["conflicts"]))
        lines.append(
            f"gate prebuilt_engine: {'PASS' if prebuilt['ok'] else 'FAIL'}"
            + (f" ({prebuilt.get('engine_tag')})" if prebuilt.get("engine_tag") else "")
        )
        if prebuilt.get("error"):
            lines.append(f"  error: {prebuilt['error']}")
    if report.get("new_workflows"):
        lines.append("new_workflows: " + ", ".join(report["new_workflows"]))
    if payload.get("applied"):
        lines.append(f"applied: true (branch={payload['branch']}, commit={payload['merge_commit'][:12]})")
        if payload.get("tests") is not None:
            lines.append(f"personal_tests: {'PASS' if payload['tests']['ok'] else 'FAIL'}")
    for rec in report.get("recommendations", []):
        lines.append(f"recommendation: {rec}")
    for step in payload.get("next_steps", []):
        lines.append(f"next: {step}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Check and safely merge React Native upstream security updates.")
    subparsers = parser.add_subparsers(dest="command")

    check_parser = subparsers.add_parser("check", help="Inspect the latest stable upstream release without modifying Git.")
    check_parser.add_argument("--target", help="Specific stable upstream tag (e.g. v0.2.50)")
    check_parser.add_argument("--json", action="store_true", help="Print structured JSON output")

    apply_parser = subparsers.add_parser("apply", help="Merge an eligible security update onto a task branch and run personal checks.")
    apply_parser.add_argument("--target", help="Specific stable upstream tag (e.g. v0.2.50)")
    apply_parser.add_argument("--branch", help="Task branch name (default: update/upstream-<version>)")
    apply_parser.add_argument("--skip-tests", action="store_true", help="Skip personal node unit tests after merge")
    apply_parser.add_argument("--json", action="store_true", help="Print structured JSON output")

    disable_parser = subparsers.add_parser("disable-upstream-workflows", help="Disable all active upstream workflows on the personal fork except ci.yml.")
    disable_parser.add_argument("--json", action="store_true", help="Print structured JSON output")

    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[2]
    command = args.command or "check"

    if command == "disable-upstream-workflows":
        result = disable_upstream_workflows()
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"kept: {[w['path'] for w in result['kept']]}")
            print(f"disabled: {[w['path'] for w in result['disabled']]}")
            print(f"already_disabled: {len(result['already_disabled'])}")
        return 0

    if command == "check":
        result = check_security_update(repo, target_tag=getattr(args, "target", None))
        if getattr(args, "json", False):
            print(json.dumps(result, indent=2))
        else:
            print(format_report(result))
        return 0 if result["status"] in ("eligible", "up_to_date") else 2

    if command == "apply":
        result = apply_security_update(repo, target_tag=args.target, branch=args.branch, skip_tests=args.skip_tests)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(format_report(result))
        if result["applied"]:
            if result["tests"] is not None and not result["tests"]["ok"]:
                return 3
            return 0
        return 0 if result["report"]["status"] == "up_to_date" else 2

    return 1


if __name__ == "__main__":
    sys.exit(main())
