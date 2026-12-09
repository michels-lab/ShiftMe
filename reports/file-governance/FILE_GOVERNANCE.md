# File steward: repository file audit

All tracked files classified; Markdown/text docs inspected with size cap. Binary/media-content validity and untracked files not assessed.
No file is auto-deleted or declared unused.

## Coverage

Tracked: 95; classified: 90; readable documents: 10; above read cap: 0; findings: 2.

## File roles

| Role | Count |
|---|---:|
| agent | 10 |
| asset | 2 |
| bitacora | 1 |
| build_script | 1 |
| config | 6 |
| document | 7 |
| index | 2 |
| source | 33 |
| test | 20 |
| text_metadata | 2 |
| workflow | 6 |

## Findings (human review required)

- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** PROJECT_LOG.md: 10 implementation/config paths changed since this log's last commit; examples: shiftme/__main__.py, shiftme/archive_preview.py, shiftme/archive_publish.py, shiftme/full_backup.py, shiftme/recovery.py, shiftme/snapshots.py. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID 5f162bc054eef344)
- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** docs/INFRASTRUCTURE_AUDIT.md: 47 implementation/config paths changed since this log's last commit; examples: .github/workflows/windows-approved-setup.yml, .github/workflows/windows-package-smoke.yml, .gitignore, .michelslab/project-progress.json, branding/developer-profile.json, packaging/windows/ShiftMe.iss. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID 42aa219f7f10b6a8)

Complete path → purpose/role/certainty list lives in FILE_GOVERNANCE.json. SUMMARY.json has counts only for master polling.
A dated file, duplicate, or suspicious name is an **investigation candidate**, not unwanted material.
No historical files, audit logs or evidence may be deleted automatically.
