# File steward: repository file audit

All tracked files classified; Markdown/text docs inspected with size cap. Binary/media-content validity and untracked files not assessed.
No file is auto-deleted or declared unused.

## Coverage

Tracked: 155; classified: 150; readable documents: 11; above read cap: 0; findings: 2.

## File roles

| Role | Count |
|---|---:|
| agent | 10 |
| asset | 5 |
| bitacora | 1 |
| build_script | 1 |
| config | 8 |
| document | 8 |
| index | 2 |
| source | 58 |
| test | 45 |
| text_metadata | 5 |
| workflow | 7 |

## Findings (human review required)

- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** PROJECT_LOG.md: 46 implementation/config paths changed since this log's last commit; examples: .github/workflows/windows-package-smoke.yml, shiftme/__main__.py, shiftme/about.py, shiftme/backup_coordinator.py, shiftme/core.py, shiftme/derived_repair.py. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID 30ca338bb1b971fc)
- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** docs/INFRASTRUCTURE_AUDIT.md: 106 implementation/config paths changed since this log's last commit; examples: .gitattributes, .github/workflows/windows-approved-setup.yml, .github/workflows/windows-cross-version-upgrade.yml, .github/workflows/windows-native-runtime.yml, .github/workflows/windows-package-smoke.yml, .gitignore. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID a6dd1d636d0589c9)

Complete path → purpose/role/certainty list lives in FILE_GOVERNANCE.json. SUMMARY.json has counts only for master polling.
A dated file, duplicate, or suspicious name is an **investigation candidate**, not unwanted material.
No historical files, audit logs or evidence may be deleted automatically.
