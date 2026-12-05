#!/usr/bin/env python3
"""ADR trigger check for pull requests.

If the PR diff hits a trigger and the same PR does not add docs/adr/NNNN-*.md,
the check flags it.

ADR_CHECK_FAIL_FROM: date in Europe/Zagreb from which a missed ADR fails
the job (exit 1). Until that date the job only warns (exit 0).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# Switch date. Warn (exit 0) until this date; fail (exit 1) from this date on.
# Timezone: Europe/Zagreb.
ADR_CHECK_FAIL_FROM = date(2026, 12, 21)
TZ = ZoneInfo("Europe/Zagreb")

ADR_ADDED_RE = re.compile(r"^docs/adr/(\d{4})-(.+)\.md$")
SKIP_ADR_NAMES = {"0000-template.md", "README.md"}
SKIP_REASON_RE = re.compile(r"^ADR-skip:\s*(.+)$", re.MULTILINE | re.IGNORECASE)

SEMVER_RE = re.compile(
    r"^[^\d]*?(\d+)\.(\d+)\.(\d+)"
)


def repo_config(repo: str) -> dict:
    """Path patterns per repository, taken from the real tree."""
    if repo == "actp-kernel":
        return {
            "schema": [
                r"^script/RegisterConfigSnapshotSchema\.s\.sol$",
            ],
            "keys_auth_payments": [
                r"^docs/AIP14B-EVALUATOR-KEY-CUSTODY\.md$",
                r"^script/DeployMultisig\.s\.sol$",
                r"^src/relay/",
                r"^src/identity/",
                r"^ops/aip14b/paymaster-allowlist-decision\.md$",
                r"(^|/)[^/]*custody[^/]*$",
                r"(^|/)[^/]*multisig[^/]*$",
            ],
            "contract_deploy": [
                r"^script/(Deploy|Approve|Init|VerifyDeploy).*\.s\.sol$",
                r"^docs/AIP14B-KERNEL-UPGRADE\.md$",
                r"^deployments/[^/]+\.json$",
                r"^deployments/scripts/",
            ],
            "source_roots": ("src/",),
            "lib_root": "lib/",
            "package_files": ("package.json",),
            "python_req_files": ("requirements.txt", "requirements.in", "pyproject.toml"),
            "remappings_file": "remappings.txt",
        }
    if repo == "artha-lab":
        return {
            "schema": [
                r"^drizzle/",
                r"^drizzle\.config\.ts$",
                r"^src/db/schema.*\.ts$",
                r"^scripts/migrate-prod\.ts$",
                r"^scripts/migrate-to-supabase\.ts$",
            ],
            "keys_auth_payments": [
                r"^src/lib/auth\.ts$",
                r"^src/lib/auth-crypto\.ts$",
                r"^src/lib/agent-auth\.ts$",
                r"^src/lib/bank-auth\.ts$",
                r"^src/app/login/",
                r"^scripts/setup-auth-users\.ts$",
                r"^scripts/issue-agent-token\.ts$",
                r"^src/app/api/bank/",
                r"^src/db/bank-actions\.ts$",
                r"(^|/).*(^|/)payments?/",
                r"(^|/)[^/]*payment[^/]*$",
            ],
            "contract_deploy": [],
            "source_roots": ("src/",),
            "lib_root": None,
            "package_files": ("package.json",),
            "python_req_files": ("requirements.txt", "requirements.in", "pyproject.toml"),
            "remappings_file": None,
        }
    raise SystemExit(f"unknown repo config: {repo}")


def parse_now(s: str | None) -> datetime:
    if not s:
        return datetime.now(TZ)
    raw = s.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def parse_name_status(text: str) -> list[tuple[str, str, str]]:
    """Return (status, path, old_path) rows. status is A/M/D/R/C."""
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status = parts[0]
        code = status[0]
        if code in {"R", "C"} and len(parts) >= 3:
            rows.append((code, parts[2], parts[1]))
        elif len(parts) >= 2:
            rows.append((code, parts[1], parts[1] if code != "A" else ""))
    return rows


def path_matches(path: str, patterns: list[str]) -> bool:
    return any(re.search(p, path) for p in patterns)


def parse_semver(v: str) -> tuple[int, int, int] | None:
    if not v:
        return None
    m = SEMVER_RE.search(str(v).strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def dep_triggers(old: dict, new: dict, source: str) -> list[str]:
    hits = []
    old_d = old or {}
    new_d = new or {}
    for name, ver in new_d.items():
        if name not in old_d:
            hits.append(f"{source}: added runtime dependency {name} ({ver})")
            continue
        a, b = parse_semver(old_d[name]), parse_semver(ver)
        if a and b and b[0] > a[0]:
            hits.append(
                f"{source}: major bump of {name} ({old_d[name]} -> {ver})"
            )
    return hits


def load_json_deps(text: str) -> dict:
    if not text or not text.strip():
        return {}
    data = json.loads(text)
    return data.get("dependencies") or {}


def load_pyproject_deps(text: str) -> dict:
    """Minimal parse of project.dependencies / project.optional is ignored."""
    deps = {}
    if not text:
        return deps
    # PEP 621 array
    in_deps = False
    for line in text.splitlines():
        if re.match(r"^\[project\]", line):
            continue
        if re.match(r"^dependencies\s*=", line):
            in_deps = True
            if "]" in line.split("=", 1)[1]:
                in_deps = False
            for item in re.findall(r'"([^"]+)"', line):
                name, _, ver = item.partition(" ")
                deps[name] = ver or item
            continue
        if in_deps:
            if line.strip().startswith("]"):
                in_deps = False
                continue
            m = re.search(r'"([^"]+)"', line)
            if m:
                item = m.group(1)
                name = re.split(r"[<>=!~ ]", item, 1)[0]
                deps[name] = item
    # poetry
    in_poetry = False
    for line in text.splitlines():
        if line.strip() == "[tool.poetry.dependencies]":
            in_poetry = True
            continue
        if in_poetry:
            if line.startswith("["):
                break
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                k = k.strip()
                if k != "python":
                    deps[k] = v.strip().strip("\"'")
    return deps


def load_requirements(text: str) -> dict:
    deps = {}
    if not text:
        return deps
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("-"):
            continue
        name = re.split(r"[<>=!~\[]", s, 1)[0].strip()
        if name:
            deps[name] = s
    return deps


def git_show(rev: str, path: str) -> str | None:
    r = subprocess.run(
        ["git", "show", f"{rev}:{path}"],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        return None
    return r.stdout


def remapping_names(text: str) -> set[str]:
    names = set()
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        names.add(s)
    return names


def detect(rows, cfg, file_loader) -> tuple[list[str], list[str]]:
    """Return (triggers, added_adr_files)."""
    hits: list[str] = []
    adrs: list[str] = []
    added_lib_roots: set[str] = set()

    for status, path, old in rows:
        base = Path(path).name
        if (
            status == "A"
            and ADR_ADDED_RE.match(path)
            and base not in SKIP_ADR_NAMES
            and not path.endswith("0000-template.md")
        ):
            adrs.append(path)

        if path_matches(path, cfg["schema"]) and status in {"A", "M", "D", "R"}:
            hits.append(f"schema/migration: {status} {path}")

        if path_matches(path, cfg["keys_auth_payments"]) and status in {
            "A",
            "M",
            "D",
            "R",
        }:
            hits.append(f"keys/auth/payments: {status} {path}")

        if path_matches(path, cfg["contract_deploy"]) and status in {
            "A",
            "M",
            "D",
            "R",
        }:
            hits.append(f"contract deploy/upgrade/parameter: {status} {path}")

        if status == "D" and path.startswith(cfg["source_roots"]):
            hits.append(f"deleted source: D {path}")

        # Only the lib root itself (a new submodule / gitlink), not a new
        # file inside an already-present library.
        lib_root = cfg.get("lib_root")
        if lib_root and status == "A" and path.startswith(lib_root):
            parts = path.split("/")
            if len(parts) == 2 and parts[1]:
                added_lib_roots.add(parts[1])

    for name in sorted(added_lib_roots):
        hits.append(f"runtime dependency: new lib/{name}/")

    # package.json / python deps / remappings, via file_loader(path) -> (old, new)
    for p in cfg["package_files"]:
        old_t, new_t = file_loader(p)
        if old_t is None and new_t is None:
            continue
        try:
            hits.extend(
                dep_triggers(
                    load_json_deps(old_t or "{}"),
                    load_json_deps(new_t or "{}"),
                    p,
                )
            )
        except json.JSONDecodeError as e:
            hits.append(f"{p}: could not parse JSON ({e})")

    for p in cfg["python_req_files"]:
        old_t, new_t = file_loader(p)
        if old_t is None and new_t is None:
            continue
        loader = load_pyproject_deps if p.endswith(".toml") else load_requirements
        hits.extend(dep_triggers(loader(old_t or ""), loader(new_t or ""), p))

    remap = cfg.get("remappings_file")
    if remap:
        old_t, new_t = file_loader(remap)
        if new_t is not None:
            added = remapping_names(new_t) - remapping_names(old_t or "")
            for line in sorted(added):
                hits.append(f"{remap}: new remapping {line}")

    # de-dup while keeping order
    seen = set()
    uniq = []
    for h in hits:
        if h not in seen:
            seen.add(h)
            uniq.append(h)
    return uniq, adrs


def decide(hits, adrs, labels, skip_reason, skip_who, today: date) -> tuple[str, int, str]:
    fail_on = today >= ADR_CHECK_FAIL_FROM
    labels = {x.lower() for x in labels}
    has_skip = "adr-skip" in labels
    has_freeze = "freeze-bugfix" in labels

    if not hits:
        return "PASS", 0, "No ADR trigger in this diff."

    if adrs:
        return (
            "PASS",
            0,
            "Trigger(s) present and this PR adds an ADR: " + ", ".join(adrs),
        )

    body = "Trigger(s) present and no new docs/adr/NNNN-*.md in this PR."
    if has_skip:
        why = skip_reason or "ADR-skip reason missing from the PR body (expected a line 'ADR-skip: <reason>')."
        who = skip_who or "unknown"
        return (
            "WARN",
            0,
            f"{body} Label adr-skip applied. Who: {who}. Why: {why}",
        )
    if has_freeze:
        return (
            "WARN",
            0,
            f"{body} Label freeze-bugfix applied: flagged as a warning, never a fail.",
        )
    if fail_on:
        return "FAIL", 1, body + f" Fail mode is on (from {ADR_CHECK_FAIL_FROM.isoformat()} Europe/Zagreb)."
    return (
        "WARN",
        0,
        body
        + f" Warn-only until {ADR_CHECK_FAIL_FROM.isoformat()} (Europe/Zagreb).",
    )


def write_outputs(verdict, code, explanation, hits, adrs, today):
    lines = [
        f"## ADR check: {verdict}",
        "",
        explanation,
        "",
        f"- Today (Europe/Zagreb): {today.isoformat()}",
        f"- Fail from: {ADR_CHECK_FAIL_FROM.isoformat()} (Europe/Zagreb)",
        f"- Added ADR files: {', '.join(adrs) if adrs else '(none)'}",
        "",
        "### Triggers",
    ]
    if hits:
        lines.extend(f"- {h}" for h in hits)
    else:
        lines.append("- (none)")
    text = "\n".join(lines) + "\n"

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text)

    annotation = "error" if code else ("warning" if verdict == "WARN" else "notice")
    print(f"::{annotation}::{verdict}: {explanation}")
    print(text)
    return code


def make_loader(base: str | None, head: str | None, overrides: dict):
    def load(path: str):
        if path in overrides:
            return overrides[path]
        if not base or not head:
            return None, None
        return git_show(base, path), git_show(head, path)

    return load


def name_status_from_git(base: str, head: str) -> str:
    r = subprocess.run(
        ["git", "diff", "--name-status", "-M", f"{base}...{head}"],
        capture_output=True,
        text=True,
        check=True,
    )
    return r.stdout


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Check a PR diff for missing ADRs.")
    p.add_argument("--repo", required=True, choices=("actp-kernel", "artha-lab"))
    p.add_argument("--name-status", help="git diff --name-status output file (or -)")
    p.add_argument("--base", help="git base SHA")
    p.add_argument("--head", help="git head SHA")
    p.add_argument("--labels", default="", help="comma-separated PR labels")
    p.add_argument("--pr-body", help="PR body file (or -)")
    p.add_argument("--pr-author", default="", help="login of the PR author")
    p.add_argument("--now", help="ISO datetime override (for tests)")
    p.add_argument("--old-package", help="path to base package.json")
    p.add_argument("--new-package", help="path to head package.json")
    args = p.parse_args(argv)

    if args.name_status:
        raw = sys.stdin.read() if args.name_status == "-" else Path(args.name_status).read_text()
    elif args.base and args.head:
        raw = name_status_from_git(args.base, args.head)
    else:
        p.error("provide --name-status or both --base and --head")

    rows = parse_name_status(raw)
    cfg = repo_config(args.repo)
    overrides = {}
    if args.old_package or args.new_package:
        old = Path(args.old_package).read_text() if args.old_package else "{}"
        new = Path(args.new_package).read_text() if args.new_package else "{}"
        overrides["package.json"] = (old, new)
    loader = make_loader(args.base, args.head, overrides)
    hits, adrs = detect(rows, cfg, loader)

    body = ""
    if args.pr_body:
        body = sys.stdin.read() if args.pr_body == "-" else Path(args.pr_body).read_text()
    m = SKIP_REASON_RE.search(body or "")
    skip_reason = m.group(1).strip() if m else None
    labels = [x.strip() for x in args.labels.split(",") if x.strip()]
    today = parse_now(args.now).date()
    verdict, code, explanation = decide(
        hits, adrs, labels, skip_reason, args.pr_author, today
    )
    return write_outputs(verdict, code, explanation, hits, adrs, today)


if __name__ == "__main__":
    sys.exit(main())
