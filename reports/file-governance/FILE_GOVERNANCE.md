# File steward: repository file audit

All tracked files classified; Markdown/text docs inspected with size cap. Binary/media-content validity and untracked files not assessed.
No file is auto-deleted or declared unused.

## Coverage

Tracked: 181; classified: 176; readable documents: 13; above read cap: 0; findings: 2.

## File roles

| Role | Count |
|---|---:|
| agent | 10 |
| asset | 5 |
| bitacora | 1 |
| build_script | 1 |
| config | 8 |
| document | 10 |
| index | 2 |
| source | 72 |
| test | 54 |
| text_metadata | 5 |
| workflow | 8 |

## Findings (human review required)

- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** PROJECT_LOG.md: 21 implementation/config paths changed since this log's last commit; examples: packaging/windows/ShiftMe.iss, shiftme/__main__.py, shiftme/collection_export.py, shiftme/collection_share.py, shiftme/install_lifecycle.py, shiftme/native_events.py. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID 0098cbdf1f638e78)
- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** docs/INFRASTRUCTURE_AUDIT.md: 131 implementation/config paths changed since this log's last commit; examples: .gitattributes, .github/workflows/ci.yml, .github/workflows/living-worlds-intake-readback.yml, .github/workflows/windows-approved-setup.yml, .github/workflows/windows-cross-version-upgrade.yml, .github/workflows/windows-native-runtime.yml. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID 6993e2b38a4dbc6b)

Complete path → purpose/role/certainty list lives in FILE_GOVERNANCE.json. SUMMARY.json has counts only for master polling.
A dated file, duplicate, or suspicious name is an **investigation candidate**, not unwanted material.
No historical files, audit logs or evidence may be deleted automatically.
