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
9. Adds a new recurring cost above the threshold. **PROPOSED, pending Damir:** a recurring cost of 25 EUR/month or more, or a one-off of 200 EUR or more.

### Not needed for

Copy, docs without code, tests only, a pure bugfix with no trigger above.

### Freeze protection

While an ACTP freeze is active, a pure freeze or bugfix PR with no new trigger must not be blocked for lack of an ADR. If such a PR does introduce a trigger (for example a contract parameter change), the ADR is required as usual.

### Keys, auth and payments

The ADR must name the ID of Damir's DA (yes) with a short quote. No DA, no merge. The ADR does not grant approval.

### Form check

Reviewers may check the form (fields present, at least two options with reasons for rejection, decision names exactly what the diff introduces). Only Damir decides whether a decision was right.
