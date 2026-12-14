# File steward: repository file audit

All tracked files classified; Markdown/text docs inspected with size cap. Binary/media-content validity and untracked files not assessed.
No file is auto-deleted or declared unused.

## Coverage

Tracked: 176; classified: 171; readable documents: 12; above read cap: 0; findings: 2.

## File roles

| Role | Count |
|---|---:|
| agent | 10 |
| asset | 5 |
| bitacora | 1 |
| build_script | 1 |
| config | 8 |
| document | 9 |
| index | 2 |
| source | 70 |
| test | 52 |
| text_metadata | 5 |
| workflow | 8 |

## Findings (human review required)

- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** PROJECT_LOG.md: 13 implementation/config paths changed since this log's last commit; examples: .github/workflows/living-worlds-intake-readback.yml, shiftme/__main__.py, shiftme/collection_export.py, shiftme/collection_import.py, shiftme/collection_review.py, shiftme/collection_share.py. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID d822212ac86f68f9)
- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** docs/INFRASTRUCTURE_AUDIT.md: 127 implementation/config paths changed since this log's last commit; examples: .gitattributes, .github/workflows/ci.yml, .github/workflows/living-worlds-intake-readback.yml, .github/workflows/windows-approved-setup.yml, .github/workflows/windows-cross-version-upgrade.yml, .github/workflows/windows-native-runtime.yml. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID 05b856832cd01425)

Complete path → purpose/role/certainty list lives in FILE_GOVERNANCE.json. SUMMARY.json has counts only for master polling.
A dated file, duplicate, or suspicious name is an **investigation candidate**, not unwanted material.
No historical files, audit logs or evidence may be deleted automatically.
