# File steward: repository file audit

All tracked files classified; Markdown/text docs inspected with size cap. Binary/media-content validity and untracked files not assessed.
No file is auto-deleted or declared unused.

## Coverage

Tracked: 364; classified: 359; readable documents: 14; above read cap: 0; findings: 2.

## File roles

| Role | Count |
|---|---:|
| agent | 10 |
| asset | 120 |
| bitacora | 1 |
| build_script | 1 |
| config | 30 |
| document | 11 |
| index | 2 |
| source | 96 |
| test | 76 |
| text_metadata | 4 |
| workflow | 8 |

## Findings (human review required)

- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** PROJECT_LOG.md: 6 implementation/config paths changed since this log's last commit; examples: shiftme/archive_envelope.py, shiftme/collection_transport.py, shiftme/full_backup.py, shiftme/recovery.py, tests/test_archive_envelope.py, tests/test_wallpaper_engine.py. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID de9c090ecbba962c)
- **REVIEW / POTENTIAL_UNLOGGED_CHANGES** docs/INFRASTRUCTURE_AUDIT.md: 199 implementation/config paths changed since this log's last commit; examples: .gitattributes, .github/workflows/ci.yml, .github/workflows/living-worlds-intake-readback.yml, .github/workflows/windows-approved-setup.yml, .github/workflows/windows-cross-version-upgrade.yml, .github/workflows/windows-native-runtime.yml. Next: Inspect diffs and reconcile only meaningful decisions/results in the canonical log (ID fe208161cd80238c)

Complete path → purpose/role/certainty list lives in FILE_GOVERNANCE.json. SUMMARY.json has counts only for master polling.
A dated file, duplicate, or suspicious name is an **investigation candidate**, not unwanted material.
No historical files, audit logs or evidence may be deleted automatically.
