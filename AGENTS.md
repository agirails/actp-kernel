# AGENTS.md

Rules for agents working in this repository.

## Architecture decision records (ADR), pilot from 2026-12-05

Status: pilot, review on 2027-01-05. Approved by Damir on 2026-12-05 ("Da, odmah"). Scope of the pilot: `actp-kernel` and the Artha app (`artha-lab`).

An ADR is a short record of why a decision was made and which options were rejected. It never replaces an ODLUKA or Damir's explicit yes. It only records it.

### Rule

- The ADR goes in the **same PR** as the change, **before the audit** (audit-sha / Codex). An ADR merged in a later PR, or after the task is marked Done, does not count.
- File: `docs/adr/NNNN-short-title.md` (next free number, four digits). Start from `docs/adr/0000-template.md` and add a row to `docs/adr/README.md`.
- The ADR links to the ODLUKA entry (date, time, channel) instead of restating the decision text. Do not write the same decision twice.

### Triggers (an ADR is required when the PR does any of these)

1. Adds or major-upgrades a **runtime** dependency. Not dev dependencies, not patch bumps.
2. Changes the data model or schema.
3. Touches keys, auth or payments.
4. Deploys, upgrades or changes parameters of a contract.
5. Changes the agent permission model.
6. Changes data retention or anything GDPR-related.
7. Deletes or replaces a component or module.
8. Changes architecture or infrastructure.
9. Adds a new cost above the threshold in the internal SOP.

### Not needed for

Copy, docs without code, tests only, a pure bugfix with no trigger above.

### Freeze protection

While an ACTP freeze is active, a pure freeze or bugfix PR with no new trigger must not be blocked for lack of an ADR. If such a PR does introduce a trigger (for example a contract parameter change), the ADR is required as usual.

### Keys, auth and payments

The ADR must name the ID of Damir's DA (yes) with a short quote. No DA, no merge. The ADR does not grant approval.

### Form check

Reviewers may check the form (fields present, at least two options with reasons for rejection, decision names exactly what the diff introduces). Only Damir decides whether a decision was right.

### CI check

A GitHub Actions workflow is intended at `.github/workflows/adr-check.yml` and runs `scripts/check-adr.py` on every pull request. The workflow YAML is in this PR as `scripts/adr-check.workflow.yml` (it could not be written under `.github/workflows/` with the token that opened the PR, which lacks the `workflow` scope). Once that file is in `.github/workflows/adr-check.yml`, the check is active.

If the diff matches an ADR trigger and the same PR does not add a `docs/adr/NNNN-*.md` file, the check flags it. Until 2026-12-21 (Europe/Zagreb) it only warns and the job exits 0. From 2026-12-21 it fails (exit 1). The switch date is the constant `ADR_CHECK_FAIL_FROM` at the top of the script.

Label `adr-skip` is a manual override: put a line `ADR-skip: <reason>` in the PR body; the job logs who and why and does not fail. Label `freeze-bugfix` is for a pure freeze or bugfix PR: a trigger is still flagged, but only as a warning, never a fail.
