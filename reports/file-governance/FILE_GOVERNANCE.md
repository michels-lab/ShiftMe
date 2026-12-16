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

- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** PROJECT_LOG.md: 8 implementation/config paths changed since this log's last commit; examples: shiftme/__main__.py, shiftme/update_download.py, shiftme/update_install.py, shiftme/update_ui.py, tests/test_update_download.py, tests/test_update_install.py. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID 810bd115577563c3)
- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** docs/INFRASTRUCTURE_AUDIT.md: 131 implementation/config paths changed since this log's last commit; examples: .gitattributes, .github/workflows/ci.yml, .github/workflows/living-worlds-intake-readback.yml, .github/workflows/windows-approved-setup.yml, .github/workflows/windows-cross-version-upgrade.yml, .github/workflows/windows-native-runtime.yml. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID 6993e2b38a4dbc6b)

Complete path → purpose/role/certainty list lives in FILE_GOVERNANCE.json. SUMMARY.json has counts only for master polling.
A dated file, duplicate, or suspicious name is an **investigation candidate**, not unwanted material.
No historical files, audit logs or evidence may be deleted automatically.
