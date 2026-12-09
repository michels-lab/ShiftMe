# ShiftMe initial acceptance route

30% (3/10 verified), from 20%. M03 accepts synthetic recovery/migration/concurrency and portable archive implementation plus exact-head tests; no installed upgrade or physical off-device proof. M04 and M05 remain pending because approved product mark, final rendered candidate, installed startup and actual power/resume acceptance are not complete.

- M01: Schedule/core source tests and integration — verified.
- M02: Windows preview/import and automatic scheduling source/runtime QA — verified.
- M03: Durable recovery, migration, concurrency and export/import — verified.
- M04: Approved identity and About rendered QA — pending.
- M05: Windows installed startup, tray and power/resume — pending.
- M06: Windows installer/updater/physical wallpaper acceptance — pending.
- M07: Android features and installed device QA — pending.
- M08: Secure cross-device sync, offline and conflicts — pending.
- M09: Unified stable release integrity — pending.
- M10: Owner physical acceptance Windows and Android — pending.

No stable release. Master synchronization pending. See PROJECT_LOG.md and machine-readable evidence.

## 2026-12-09 — Windows Granada: full recovery, packaged lifecycle and identity

**20% → 30% (3/10)**. Five product PRs integrated: [#11](https://github.com/michels-lab/ShiftMe/pull/11) full-library archive and corrupt generations, exact b9462134 3/3 PASS → a1a8f9ef; [#12](https://github.com/michels-lab/ShiftMe/pull/12) combined actual packaged launch, 81eda44e 3/3 PASS → 5e9e2b53; [#13](https://github.com/michels-lab/ShiftMe/pull/13) native tray, opt-in frozen executable startup and safe pause, 7817bf7b 4/4 PASS → 88ae120b; [#14](https://github.com/michels-lab/ShiftMe/pull/14) automatic full-library generations and guarded restore, d5a2e6d4 4/4 PASS → bde5ced0; [#16](https://github.com/michels-lab/ShiftMe/pull/16) immediate two-generation seed, legacy migration and interrupted promotion, 74ba2e59 4/4 PASS → 14f780fe3ca6dbfe662c079ed8a82c41e13db761. [Lifecycle Windows job 148458242152](https://github.com/michels-lab/ShiftMe/actions/runs/48347415933) actually registered notification icon, roundtripped a disposable registry key and exercised Tk queue/background/pause; no physical login or reboot. [Recovery 38 tests](https://github.com/michels-lab/ShiftMe/actions/runs/48348268698) and [combined 41 tests](https://github.com/michels-lab/ShiftMe/actions/runs/48349897548) PASS, including legacy four-BMP migration, failed second archive seed and interruption before second directory promotion without replacing primary/existing theme. M03 source/runtime synthetic data recovery accepted; actual installed upgrade and physical independent backup remain separate gates. Initial two copies may represent same content, then retain newest and previous verified state; not off-device or cross-directory ACID. Archive verification is synchronous/bounded.

[File Steward](https://github.com/michels-lab/ShiftMe/actions/runs/48350363411) exact source 14f780fe, 64 tracked, 59 classified, 5 report exclusions, 2 review findings; independently matched exact run/attempt/digest and report-only drift to fbd32586715cad95fce3c0546f88aa84db0bec17 at observation. This proof does not automatically certify later source/report checkpoints.

[#15](https://github.com/michels-lab/ShiftMe/pull/15) adopts public canonical portrait and studio lockup exact blobs 18fe1a68/7fd48093, real product-first About, five icon+name contacts and actual extracted package ZIP hash/canonical visual gate. [Earlier packaged run](https://github.com/michels-lab/ShiftMe/actions/runs/48349533365) SUCCESS (4 captures; package SHA256 59d15740a344b5a15cdc6209dc464379090122f8a92109f7a547e960f91ab624); same SHA Windows CI 48349519525/48349533375 failed on Tk objects collected by non-GUI worker. Root cause/detection gap: closed dialogs/app resources survived until later worker allocation/GC; explicit GUI-thread cleanup, cancel scheduled callbacks, close and weakref regression added e1e9a136 and reconciled to `78944c354fdecb8d3c218ed79ca93010ed141e2d`. Exact runs 48350484959 queued/pending, 48350485244 queued/pending, 48350485196 queued/pending, 48350462177 queued/pending at observation. Do not merge until all applicable checks green and base reconciled. No approved product logo/license, Setup, owner physical acceptance, Android/sync or release. No separate Developer Edition, paid service or independent agent run. No persistent unexplained failure identified yet; escalate if corrected exact CI repeats.
