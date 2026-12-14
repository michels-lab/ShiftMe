# File steward: repository file audit

All tracked files classified; Markdown/text docs inspected with size cap. Binary/media-content validity and untracked files not assessed.
No file is auto-deleted or declared unused.

## Coverage

Tracked: 173; classified: 168; readable documents: 12; above read cap: 0; findings: 2.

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
| source | 68 |
| test | 51 |
| text_metadata | 5 |
| workflow | 8 |

## Findings (human review required)

- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** PROJECT_LOG.md: 10 implementation/config paths changed since this log's last commit; examples: .github/workflows/living-worlds-intake-readback.yml, shiftme/__main__.py, shiftme/collection_import.py, shiftme/collection_review.py, shiftme/collection_transport.py, tests/test_collection_import.py. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID 7fca1f2be86fa7f0)
- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** docs/INFRASTRUCTURE_AUDIT.md: 124 implementation/config paths changed since this log's last commit; examples: .gitattributes, .github/workflows/ci.yml, .github/workflows/living-worlds-intake-readback.yml, .github/workflows/windows-approved-setup.yml, .github/workflows/windows-cross-version-upgrade.yml, .github/workflows/windows-native-runtime.yml. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID 24b01d3bf1890b1f)

Complete path → purpose/role/certainty list lives in FILE_GOVERNANCE.json. SUMMARY.json has counts only for master polling.
A dated file, duplicate, or suspicious name is an **investigation candidate**, not unwanted material.
No historical files, audit logs or evidence may be deleted automatically.
