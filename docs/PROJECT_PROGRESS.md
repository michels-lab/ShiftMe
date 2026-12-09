# ShiftMe initial acceptance route

20% (2/10 verified), from 10%. The second milestone covers Windows source/UI and actual hosted wallpaper runtime, not final installed/physical acceptance. See PROJECT_LOG.md and machine-readable progress for exact evidence.

- M01: Schedule/core source tests and integration — verified.
- M02: Windows preview/import and automatic scheduling source/runtime QA — verified.
- M03: Durable recovery, migration, concurrency and export/import — pending.
- M04: Approved identity and About rendered QA — pending.
- M05: Windows installed startup, tray and power/resume — pending.
- M06: Windows installer/updater/physical wallpaper acceptance — pending.
- M07: Android features and installed device QA — pending.
- M08: Secure cross-device sync, offline and conflicts — pending.
- M09: Unified stable release integrity — pending.
- M10: Owner physical acceptance Windows and Android — pending.

No stable release. Master registration merged; latest progress synchronization pending. Current recovery and packaged evidence candidates are not integrated. No independent reviewer run.

## 2026-12-09 — Windows Granada convergence

**10% → 20% (2/10)**. [#8](https://github.com/michels-lab/ShiftMe/pull/8) merged `7d392abe0fdfd9abaa1f11b4673f67e8ba79f4cf`: named JPEG/PNG/BMP gallery, integrity-preserved originals, selected-theme backup/import and explicit restore, OS locks and timer controls. Exact corrected candidate e0605c76 push/PR 48332483204/48332503900 SUCCESS; earlier workflow YAML parser error corrected. [#9](https://github.com/michels-lab/ShiftMe/pull/9) merged `aa71c7d4015bbfdf0a7559a904ccd111998bc917`; exact candidate 99398427 3/3 SUCCESS. First [File Steward](https://github.com/michels-lab/ShiftMe/actions/runs/48340028432) actual SUCCESS, 42/42 tracked/classified, two potential unlogged-change findings; verified exact run attempt, repository, fingerprints and report-only drift to 750033c9 at that observation. This proof does not certify later source. [#10](https://github.com/michels-lab/ShiftMe/pull/10) merged `ca6fffc85f5c73a0c1781ac25f02c21624fe9867`, reconciled candidate 247d4845 3/3 workflows SUCCESS; [native job 148431885946](https://github.com/michels-lab/ShiftMe/actions/runs/48340111317/job/148431885946) actually ran one real two-wallpaper SPI apply/readback/restore test, not skipped. Source and Tk runtime plus scheduler transitions verified; subsequent main source run 48341217874 SUCCESS, native 48341218047 and audit 48341217916 queued at observation. M02 source/runtime acceptance only; no physical device or installed acceptance.

[Master #166](https://github.com/michels-lab/Michel-Software-Standards/pull/166) integrated fbd39beb, six workflows passed; ShiftMe registered, isolation/QA tests extended. [#11](https://github.com/michels-lab/ShiftMe/pull/11) full library archive and explicit recovery continuity, receipt-bound import, corrupt backup preservation; prior d726c047 PR 48340453475 PASS; exact reconciled b9462134309d5fa8f4502b78f187c572e48d358e runs 48341490922/48341491079/48341469755 queued. [#12](https://github.com/michels-lab/ShiftMe/pull/12) 0d827ea5fece8e08b4c9e2b0ba796a4508003783, [actual packaged run](https://github.com/michels-lab/ShiftMe/actions/runs/48341037417) SUCCESS: four real Home/About captures at two sizes, actual launched normal executable, clean exit; executable SHA256 e693ce309c548bfdc317d9a396a339ff897de98d829d70daccd92b4e47df6dfb; artifact 16303567214 sha256 ccf88784d71499504dcd8c25d1018292bccec0d1857722b0dedb853bbd467ffb. No independent screenshot review claimed; remaining checks and base reconciliation pending. Installer blocked by absent owner-approved product license; no fake EULA, release, Android, paid services, real owner data or external agent runs. Full library cap 64 collections/~1 GiB; append-only not cross-directory ACID. Remaining startup/tray, actual physical acceptance, final identity, installer/updater, full recovery and Android/sync.
