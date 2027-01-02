# ShiftMe project log

## 2026-12-09 — Windows primary-display and native resume Granada

**30% → 30% (3/10).** [#17](https://github.com/michels-lab/ShiftMe/pull/17) exact candidate c905ea70 passed 5/5, merged `f5688825bd970bcc1f3630e2898e0330e935e34c`; post-merge runs 48355593974/48355594064/48355594176/48355593908 4/4 SUCCESS. [Windows job](https://github.com/michels-lab/ShiftMe/actions/runs/48355594176/job/148487802630) ran 51 tests, one native-only skip handled separately; [actual packaged run](https://github.com/michels-lab/ShiftMe/actions/runs/48355594064) captured four windows and emitted PACKAGED_PROFILE_CONTINUITY_PASS 2, digest c24380bf289ae85f12d01904f3e3675f55c7b1842a94fd14ffb349fdc9e5b157. Closed #5 synthetic recovery and #7 product-local File Steward after evidence. File Steward exact source f5688825bd970bcc1f3630e2898e0330e935e34c, run 48355593908 attempt 1, inventory fingerprint b077f64c7767dbca3e5aa00bbfc882adc4fa5268d7a17494001b500b073a614b, report-only drift verified to dd25992f61c85d1fae7208bc48b9fc84dd988d45; 74 tracked/69 classified/5 excluded/1 finding; no canonical external-watcher or deletion claim.

[#18](https://github.com/michels-lab/ShiftMe/pull/18) `2395d571c3a7032685715b9051bed518ae59fc53` implements primary-screen Windows/fit/fill, bounded cache, schema-1→2 compatibility and both backup modes, native resume/display message routing. [Native run](https://github.com/michels-lab/ShiftMe/actions/runs/48356787027) actual two tests incl adapted fit/fill apply/readback/restore PASS; [packaged run](https://github.com/michels-lab/ShiftMe/actions/runs/48356786989) four captures plus two persistent profile launches PASS, digest 353b43c011f0ddabb04ad7300f6ae2f82ab5c5bffb244222512534a4919c7968. Candidate observations 48356787795 completed/success, 48356787174 queued/pending, 48356787027 completed/success, 48356786989 completed/success, 48356766201 in_progress/pending; do not merge before all gates. Master [#177](https://github.com/michels-lab/Michel-Software-Standards/pull/177) corrects stale packaged visual audit path and adds negative checks without weakening actual Setup gate; pending integration. No approved product mark/license or physical Setup/login/power/off-device proof. No independent analyst log located or external agent run. Local clone DNS unavailable; exact hosted evidence used. No release or Android work. Shared managed contract v4 public-copy availability unresolved.


## 2026-12-09 — About convergence and Windows resume candidate

**30% → 30% (3/10).** [#15](https://github.com/michels-lab/ShiftMe/pull/15) exact corrected 78944c354fdecb8d3c218ed79ca93010ed141e2d passed all four runs 48350484959/48350485244/48350485196/48350462177, including real Windows wallpaper apply/readback/restore and extracted package Home/About capture with canonical gate. Merged `5f43ca4cf4dd6b76d7151a803051f8a243d1abb3`; four post-merge runs 48352798944/48352798487/48352799521/48352798685 SUCCESS. [#17](https://github.com/michels-lab/ShiftMe/pull/17) `c905ea70b8b0e2b0c203aecefad84703c1d9e91d` adds opt-in timer-gap and clock-jump reconciliation, bounded retry, seven deterministic tests, and portable profile relocation/cache-removal continuity. Candidate CI queued at observation, not merged. No independent analyst log located in observed trees; prior handoff and source reviewed, no external agent execution claimed. No approved product mark/license, actual Setup/update/physical login/power/off-device acceptance or release. M04 and M05 not closed; Android/sync deferred.

## 2026-12-09 — initial Windows foundation integrated
PR #1 merged e6230269ce5dbd50a9f487056a92ed43d397567f. Candidate CI push 48328754913 and PR 48328777948 SUCCESS; post-merge main 48328911135 SUCCESS. Source and Tk real-window smoke with fake wallpaper adapter; actual OS wallpaper and packaging not proven. M01 1/10 (10%). Public repo; no private master material. The managed contract is adopted from an already-public identical block verified against master; role profiles are product-local definitions, not executed agents. Candidate missing-primary guard prevents silent defaults when recovery generations exist; its exact CI is pending at preparation. Master registration remains pending.

## 2026-12-09 — Windows Granada candidate
Named JPEG/PNG/BMP gallery, preservation and integrity verification, explicit recovery preview, locked compare-before-write settings, selected-theme bundle export/import, single-instance UI and current/next phase status. New tests include malformed images, tampered bundles, missing primary and stale recovery, concurrent writer, cache removal, and gallery interactions. Candidate CI pending at preparation. Actual OS wallpaper/installed runtime, full library backup, migrations and Android/sync remain pending. No release.

## 2026-12-09 — Windows Granada convergence

**10% → 20% (2/10)**. [#8](https://github.com/michels-lab/ShiftMe/pull/8) merged `7d392abe0fdfd9abaa1f11b4673f67e8ba79f4cf`: named JPEG/PNG/BMP gallery, integrity-preserved originals, selected-theme backup/import and explicit restore, OS locks and timer controls. Exact corrected candidate e0605c76 push/PR 48332483204/48332503900 SUCCESS; earlier workflow YAML parser error corrected. [#9](https://github.com/michels-lab/ShiftMe/pull/9) merged `aa71c7d4015bbfdf0a7559a904ccd111998bc917`; exact candidate 99398427 3/3 SUCCESS. First [File Steward](https://github.com/michels-lab/ShiftMe/actions/runs/48340028432) actual SUCCESS, 42/42 tracked/classified, two potential unlogged-change findings; verified exact run attempt, repository, fingerprints and report-only drift to 750033c9 at that observation. This proof does not certify later source. [#10](https://github.com/michels-lab/ShiftMe/pull/10) merged `ca6fffc85f5c73a0c1781ac25f02c21624fe9867`, reconciled candidate 247d4845 3/3 workflows SUCCESS; [native job 148431885946](https://github.com/michels-lab/ShiftMe/actions/runs/48340111317/job/148431885946) actually ran one real two-wallpaper SPI apply/readback/restore test, not skipped. Source and Tk runtime plus scheduler transitions verified; subsequent main source run 48341217874 SUCCESS, native 48341218047 and audit 48341217916 queued at observation. M02 source/runtime acceptance only; no physical device or installed acceptance.

[Master #166](https://github.com/michels-lab/Michel-Software-Standards/pull/166) integrated fbd39beb, six workflows passed; ShiftMe registered, isolation/QA tests extended. [#11](https://github.com/michels-lab/ShiftMe/pull/11) full library archive and explicit recovery continuity, receipt-bound import, corrupt backup preservation; prior d726c047 PR 48340453475 PASS; exact reconciled b9462134309d5fa8f4502b78f187c572e48d358e runs 48341490922/48341491079/48341469755 queued. [#12](https://github.com/michels-lab/ShiftMe/pull/12) 0d827ea5fece8e08b4c9e2b0ba796a4508003783, [actual packaged run](https://github.com/michels-lab/ShiftMe/actions/runs/48341037417) SUCCESS: four real Home/About captures at two sizes, actual launched normal executable, clean exit; executable SHA256 e693ce309c548bfdc317d9a396a339ff897de98d829d70daccd92b4e47df6dfb; artifact 16303567214 sha256 ccf88784d71499504dcd8c25d1018292bccec0d1857722b0dedb853bbd467ffb. No independent screenshot review claimed; remaining checks and base reconciliation pending. Installer blocked by absent owner-approved product license; no fake EULA, release, Android, paid services, real owner data or external agent runs. Full library cap 64 collections/~1 GiB; append-only not cross-directory ACID. Remaining startup/tray, actual physical acceptance, final identity, installer/updater, full recovery and Android/sync.

## 2026-12-09 — Windows Granada: full recovery, packaged lifecycle and identity

**20% → 30% (3/10)**. Five product PRs integrated: [#11](https://github.com/michels-lab/ShiftMe/pull/11) full-library archive and corrupt generations, exact b9462134 3/3 PASS → a1a8f9ef; [#12](https://github.com/michels-lab/ShiftMe/pull/12) combined actual packaged launch, 81eda44e 3/3 PASS → 5e9e2b53; [#13](https://github.com/michels-lab/ShiftMe/pull/13) native tray, opt-in frozen executable startup and safe pause, 7817bf7b 4/4 PASS → 88ae120b; [#14](https://github.com/michels-lab/ShiftMe/pull/14) automatic full-library generations and guarded restore, d5a2e6d4 4/4 PASS → bde5ced0; [#16](https://github.com/michels-lab/ShiftMe/pull/16) immediate two-generation seed, legacy migration and interrupted promotion, 74ba2e59 4/4 PASS → 14f780fe3ca6dbfe662c079ed8a82c41e13db761. [Lifecycle Windows job 148458242152](https://github.com/michels-lab/ShiftMe/actions/runs/48347415933) actually registered notification icon, roundtripped a disposable registry key and exercised Tk queue/background/pause; no physical login or reboot. [Recovery 38 tests](https://github.com/michels-lab/ShiftMe/actions/runs/48348268698) and [combined 41 tests](https://github.com/michels-lab/ShiftMe/actions/runs/48349897548) PASS, including legacy four-BMP migration, failed second archive seed and interruption before second directory promotion without replacing primary/existing theme. M03 source/runtime synthetic data recovery accepted; actual installed upgrade and physical independent backup remain separate gates. Initial two copies may represent same content, then retain newest and previous verified state; not off-device or cross-directory ACID. Archive verification is synchronous/bounded.

[File Steward](https://github.com/michels-lab/ShiftMe/actions/runs/48350363411) exact source 14f780fe, 64 tracked, 59 classified, 5 report exclusions, 2 review findings; independently matched exact run/attempt/digest and report-only drift to fbd32586715cad95fce3c0546f88aa84db0bec17 at observation. This proof does not automatically certify later source/report checkpoints.

[#15](https://github.com/michels-lab/ShiftMe/pull/15) adopts public canonical portrait and studio lockup exact blobs 18fe1a68/7fd48093, real product-first About, five icon+name contacts and actual extracted package ZIP hash/canonical visual gate. [Earlier packaged run](https://github.com/michels-lab/ShiftMe/actions/runs/48349533365) SUCCESS (4 captures; package SHA256 59d15740a344b5a15cdc6209dc464379090122f8a92109f7a547e960f91ab624); same SHA Windows CI 48349519525/48349533375 failed on Tk objects collected by non-GUI worker. Root cause/detection gap: closed dialogs/app resources survived until later worker allocation/GC; explicit GUI-thread cleanup, cancel scheduled callbacks, close and weakref regression added e1e9a136 and reconciled to `78944c354fdecb8d3c218ed79ca93010ed141e2d`. Exact runs 48350484959 queued/pending, 48350485244 queued/pending, 48350485196 queued/pending, 48350462177 queued/pending at observation. Do not merge until all applicable checks green and base reconciled. No approved product logo/license, Setup, owner physical acceptance, Android/sync or release. No separate Developer Edition, paid service or independent agent run. No persistent unexplained failure identified yet; escalate if corrected exact CI repeats.

## 2026-12-09 — Resume and package continuity candidate
After #15 convergence, current-phase gap reconciliation, bounded retry and pause regressions; actual packaged profile relocation and cache removal test. Exact candidate CI pending; no Setup or physical acceptance claim.

## 2026-12-09 — Windows display and native resume candidate
#17 exact five runs succeeded and merged f5688825. New candidate adds primary-screen fit/fill/system modes with bounded derived cache, schema 1 migration and both backup formats, native WM_POWERBROADCAST/WM_DISPLAYCHANGE dispatch and GUI-thread reconciliation. Regression and package tests pending; no physical device, Setup, multi-monitor positioning or release claim.

### Integration confirmation — #18 and central QA

[#18](https://github.com/michels-lab/ShiftMe/pull/18) exact candidate `2395d571c3a7032685715b9051bed518ae59fc53` **5/5 SUCCESS** (48356787795/48356787027/48356786989/48356787174/48356766201), merged `7f8054451e86dd1b73535e165a6d7e986c0c9fb1`. Post-merge observations: 48357912449 queued/pending, 48357912150 queued/pending, 48357912605 queued/pending, 48357912489 queued/pending. Master [#177](https://github.com/michels-lab/Michel-Software-Standards/pull/177) exact PR validation [48356977705](https://github.com/michels-lab/Michel-Software-Standards/actions/runs/48356977705) SUCCESS, merged `0706e0d60fc8ba5f881249169222fe7517f365c0`; post-merge 48357699913 completed/skipped, 48357680507 queued/pending, 48357680423 completed/cancelled. No release, installed Setup, physical or owner acceptance. 30% (3/10) unchanged.

Master synchronization verified: [receipt `cb3882a4c2e9694b02ab5033baa845ffdce68279`](https://github.com/michels-lab/Michel-Software-Standards/commit/cb3882a4c2e9694b02ab5033baa845ffdce68279); structured QA claim released. Post-merge workflow status is recorded at its observation, not physical or release acceptance.

## 2026-12-09 — Windows Setup and installed lifecycle Granada

**30% → 30% (3/10).** #18 exact post-merge 48357912489/48357912150/48357912605/48357912449 all SUCCESS. [#19](https://github.com/michels-lab/ShiftMe/pull/19) latest `57d93f50aaa2cc7bb52653590ef8fa7f03ad9a94`: normal per-user Setup source, required complete approved legal digest receipt, welcome/EULA, unchecked desktop/taskbar guidance, app-presence mutex and exact owned startup cleanup, source-bound builder, actual installed/reinstall/uninstall harness. No actual Setup compiled because approved product legal text is missing. Intermediate `dca4c22051da59dc3b845b45922a0b2c5b0bf1f3` 4/4 SUCCESS; [Windows job](https://github.com/michels-lab/ShiftMe/actions/runs/48359623552/job/148502252851) 63 tests (2 native-only skips); transient pause persistence and fail-closed source checks passed. [Package job](https://github.com/michels-lab/ShiftMe/actions/runs/48359623607/job/148502255095) four actual captures, two profile launches, background app/mutex, busy cleanup refusal, actual tray reopen, owned startup removal, foreign registry preservation, unchanged profile. Digest 198bb2a4f2524cf5239ef9ad24138a33ab9a5667ec3102aded7154029171b65b. Latest revision adds per-profile native event, no-op duplicate background launch and existing dashboard activation; observed 48360254819 queued/pending, 48360254771 queued/pending, 48360254836 queued/pending, 48360242312 queued/pending. Master [#179](https://github.com/michels-lab/Michel-Software-Standards/pull/179) PR CI 48359835614 SUCCESS, merged d6ecff25af98d56ad48e858e01c42f7d71dd3f1a; source wiring and legal blockers separate. Issues #3/#6 commented, remain open; #4 remains open. No legal terms invented, no Setup build or installed acceptance, no release, no Android. Canonical analyst decision read; no ShiftMe-specific analyst log located. Shared managed contract v4 public-copy availability unresolved.

## 2026-12-09 — Windows installed lifecycle candidate
#18 post-merge four workflows SUCCESS. Prepare normal per-user Setup with full owner-approved license required, optional desktop/taskbar help, app-presence guard, exact owned-startup cleanup, source-bound build and installed/reinstall/uninstall smoke. License absent; actual installer build/launch is blocked and not claimed. Source regressions pending.

Packaged runtime (not Setup) now tests actual HKCU startup command on a disposable hosted runner, hidden tray launch, native mutex presence, busy removal refusal, tray reopening, clean exit, owned-entry deletion, preservation of a foreign fixture and unchanged profile hashes. Pause retains separate last-known durable settings so a transient save failure does not permanently prevent subsequent saves; recovery never enables automation implicitly. Exact candidate CI required.

Single-instance activation: a second ordinary launch signals only a profile-scoped Windows event, reopens the existing dashboard on its GUI thread and exits without changing preferences; a repeated background launch is a no-op. App lock remains the authority for a single session. Actual packaged smoke launches the same executable a second time in both modes. Native event test covers distinct profiles and auto-reset. No installer or physical login acceptance inferred.

Base reconciliation: preserved main progress receipt and candidate append-only entries; no functional source changed.

## 2026-12-09 — Windows gallery editor and selected restore candidate
#19 exact reconciled four workflows passed, merged 0bbb24bc. Implement visual four-phase memory-only draft, duplicate immutable collections, damaged collection count, exact selected archive preview and locked import with failure preservation. Candidate CI pending. No actual Setup, approved license or release.

Recover damaged derived bitmaps by explicitly selecting an ID, verifying all four original-image manifest hashes and decoding the originals into a new draft. Saving creates a separate collection; damaged data and current selection remain unchanged. Ctrl+N and Ctrl+D open new/duplicate editors. Compact Home preview adapts to window height to preserve controls. Hosted packaged gate captures actual New and Duplicate editor windows and verifies cancel preserves permanent profile bytes. Candidate evidence pending.

Library capacity is measured against the existing portable backup limits (64 collections and 1 GiB including manifest allowance). New draft, selected restore, and combined full-library restore reject a resulting over-limit library before new collection promotion; never delete existing data. The gallery displays usage. Full-library confirmation now decodes every original before asking consent; failed confirmed imports pause the live session rather than continue automation from uncertain state. Existing over-limit or damaged collections are preserved; no automatic cleanup or reduction is authorized.

## 2026-12-09 — Exact derived-image repair and backup continuity candidate
#20 exact four workflows passed and merged 5bff882d. Derived repair and original-first backup implemented; tests pending, no Setup or physical acceptance claimed.


Recovery distinguishes original bytes from regenerable BMPs. Full/selected archives verify original digests and decoding independently of damaged derived files. A missing modern manifest or damaged original still blocks backup publication. Exact repair previews identify damaged/missing BMPs, require regenerated bytes to match historical hashes, preserve damaged bytes under recovery/derived before atomic replacement, retain the collection ID and pause automation if active. Startup offers current-settings repair before older generations; gallery offers repair or a separate copy. Interrupted repairs are retryable; no originals or unknown files are deleted. A different decoder output requires the existing copy workflow.

Local generation recovery may reuse existing verified identical collection IDs only when adding every archived collection would exceed backup capacity. Portable imports still append and reject excess. Corrupt/mismatched existing data is never reused or overwritten. A packaged Windows fixture damages one derived BMP, confirms the actual recovery dialog, reopens the dashboard and verifies byte-for-byte permanent profile, same collection ID and retained damaged evidence. No physical device or Setup acceptance implied.

## 2026-12-09 — Exact derived repair and original-first recovery Granada

**30% → 30% (3/10).** [#20](https://github.com/michels-lab/ShiftMe/pull/20) candidate 4c0847b0 4/4 SUCCESS, merged 5bff882dd1453b7e3cc631c8c0d79a38ec0500a7, post-merge 4/4 SUCCESS; Windows job 148521648280 ran 76 tests (2 skips). [#21](https://github.com/michels-lab/ShiftMe/pull/21) candidate `2084312f74b17b372e98a4d83132d6cd0dd41092` exact 4/4 PASS (48365686858/48365686876/48365686986/48365662075), merged `593e4691348627510178fe398b9890a205781d6c`. Exact derived BMP repair keeps ID, original bytes and evidence; current-settings startup repair pauses active automation; original-first selected/full backup survives derived damage; local generation at capacity reuses only verified identical collections. [Windows job](https://github.com/michels-lab/ShiftMe/actions/runs/48365686876/job/148523893444) 85 tests (2 skips). [Actual package job](https://github.com/michels-lab/ShiftMe/actions/runs/48365686986/job/148523896040) 4 Home/About captures, 2 profile launches, 2 editor cancellations, PACKAGED_DERIVED_REPAIR_PASS True, 8 startup checks; digest ded18ac3b448fd09cb49b283de686582c71e3367024a92e1a91cea79638fb54b. Post-merge 48365980025 in_progress/pending, 48365980084 completed/success, 48365980110 completed/success, 48365979805 in_progress/pending. No Setup build, license approval, physical or owner acceptance, release or Android. Large-library synchronous performance and evidence retention manual review remain. No independent ShiftMe analyst execution.

### Post-merge confirmation

#21 source 593e4691348627510178fe398b9890a205781d6c: 4/4 post-merge SUCCESS (48365980084/48365980025/48365980110/48365979805). [Central receipt](https://github.com/michels-lab/Michel-Software-Standards/commit/6894eef79bdb595c7fcdb1544fddf205ec8391da) verified; claim released. No open implementation PR at observation (0 total open). 30% unchanged; actual Setup and physical acceptance remain pending.

## 2026-12-09 — Windows portable library responsiveness and retention Granada

**30% → 30% (3/10).** [#22](https://github.com/michels-lab/ShiftMe/pull/22) exact candidate `76010dc19cadd4785825db4a31c925f8810c17dd` 4/4 SUCCESS (48376629199/48376642387/48376642293/48376642551); merged `a22983958c23d68fc0561af880590ffe3ab370d4`. [Windows job](https://github.com/michels-lab/ShiftMe/actions/runs/48376629199/job/148563012635) 97 tests, 2 skipped, including real Tk cancellation, no-hardlink Windows export and late destination collision. [Package job](https://github.com/michels-lab/ShiftMe/actions/runs/48376642387/job/148563058066) 4 Home/About captures, 2 profile launches, 2 gallery cancellations, derived repair and 8 startup checks; artifact SHA-256 6189354c463a2f48fe09c19dbe39e25dc9c2bb19bb9671ec9ab3441bc2df06bd. Packaged QA is not specific packaged preview acceptance. Three coherent product improvements: skip redundant generations after checking original bytes; preflight all retention candidates; read-only threaded preview with progress and cooperative cancellation; exclusive Windows same-directory publication without NTFS hard links. Confirmed import/export and changed-profile automatic backup remain synchronous; no physical removable-media proof. Post-merge runs: 48377102820 in_progress/pending; 48377102718 in_progress/pending; 48377102843 completed/success; 48377102808 completed/success. No approved license/mark, actual Setup, update/signing, physical acceptance or release. No Android. No active ShiftMe claim observed; formal claim not created before implementation. Canonical Claude log not found (404); no independent execution claimed. Central sync pending.

### Post-merge confirmation

#22 exact main a22983958c23d68fc0561af880590ffe3ab370d4: 4/4 SUCCESS (48377102843/48377102808/48377102718/48377102820). MASTER_SYNC_BLOCKED: PR #189 reconciled against current master main, exact governance CI or merge not verified at close. [Central PR #189](https://github.com/michels-lab/Michel-Software-Standards/pull/189), reconciled candidate 16491d96fa1d2257594173a3c4262981474c6cdc. 30% (3/10); no release or owner acceptance.

## 2026-12-09 — Complete Windows archive operation lifecycle Granada

**30% → 30% (3/10).** [#23](https://github.com/michels-lab/ShiftMe/pull/23) exact candidate `d3699021f2266d36e9fe509bea29090e99150f70` 4/4 SUCCESS (48381927066/48381939104/48381939206/48381939258); integrated `1a324befa6b554fbbf7891656b6125385ade8519`. [Windows job](https://github.com/michels-lab/ShiftMe/actions/runs/48381927066/job/148581964914) 106 tests, 2 skipped, including actual Tk selected/full archive roundtrip, cancel before import, immediate/deferred durable pause, exit during confirmed writer, hidden/minimized tray dispatch, stale preferences and dangling symlink checks. [Packaged job](https://github.com/michels-lab/ShiftMe/actions/runs/48381939258/job/148582010273) normal extracted executable, 4 Home/About screenshots, 2 profile launches, 2 gallery cancellations, derived repair and 8 startup checks, artifact SHA-256 e32ef0b498780d491cc960d62fc721bff0a21c973d2aab985d4032f34117f129; packaged archive UI roundtrip itself not separately exercised. Post-change generations, selected/full archive exports, previews and confirmed imports run off Tk thread. Confirmed writes cannot be canceled mid-promotion; tray pause is immediate in session and persisted after lock release; closing defers process exit. Startup generation/recovery remains synchronous. No approved license/mark, actual Setup, update/signing, removable-media/physical acceptance or release; Android deferred. Exclusive master claim registered before implementation, canonical Claude log unavailable (404); no independent execution claimed. Post-merge CI at observation: 48382307090 completed/success; 48382307525 in_progress/pending; 48382307173 completed/success; 48382307182 in_progress/pending. Master #189 needs conflict-safe reconciliation of #22 and #23.

### Post-merge confirmation

#23 exact main `1a324befa6b554fbbf7891656b6125385ade8519`: 4/4 SUCCESS (48382307090/48382307173/48382307182/48382307525). Source and Windows job 148583343657 passed. Claim released with atomic structured handoff at [master cfc5fc8b](https://github.com/michels-lab/Michel-Software-Standards/commit/cfc5fc8bb7ec00d5a46eedff4a0d106a185b3ccb); active claim absent at observation: true. MASTER_SYNC_BLOCKED: central PR #189 exact governance CI PASS (48382612465, 48382888910), but concurrent master report updates made reconciled candidate 7acc61af03185d267737fe91c83f4f17012a237d non-mergeable again; preserve other rows. Rebase current central PR on fresh master main, validate and merge only if conflict-free. [Central PR #189](https://github.com/michels-lab/Michel-Software-Standards/pull/189). 30% (3/10); no release, actual Setup or owner physical acceptance.

## 2026-12-09 — Responsive startup and consent-bound recovery Granada

**30% → 30% (3/10).** [#24](https://github.com/michels-lab/ShiftMe/pull/24) exact candidate `6fbefea2dcfaec286bccaaca6ffe54275fbbd32e` 4/4 SUCCESS (48409591978/48409605009/48409605171/48409604962); integrated `e07c43d79669747d62f358c7c6784673c4dcc601`. [Windows job](https://github.com/michels-lab/ShiftMe/actions/runs/48409591978/job/148681206221) 117 tests, 2 skipped; 11 new regressions including missing primary, lost collection, malformed hash-consistent historical image, cancellation and stale settings receipt. [Packaged job](https://github.com/michels-lab/ShiftMe/actions/runs/48409605171/job/148681253674) normal extracted executable, 4 Home/About screenshots, 2 profile launches, 2 gallery cancellations, exact derived repair, missing-primary recovery with explicit actual dialog consent and 8 startup checks. Artifact SHA-256 0b6c786bd3d3ad56a8cbe0d42a13244df32f2bfa12efb32fe7883a6a1a2fda55. Startup checks, initial backup and recovery use worker progress before scheduler construction; normal background login remains hidden, damaged profile requires consent. Historic candidates decode originals, missing modern manifest fails closed, generation scan cancellation is not corruption. No physical media/owner acceptance, actual Setup, approved license/mark, update signing or release; Android deferred. Formal exclusive claim registered before implementation; canonical Claude log unavailable (404). Post-merge CI at observation: 48409968026 in_progress/pending; 48409967933 in_progress/pending; 48409967890 in_progress/pending; 48409968008 completed/success. Central #189 must reconcile #22–24 while preserving other projects.

### Post-merge confirmation

#24 exact main `e07c43d79669747d62f358c7c6784673c4dcc601`: 4/4 SUCCESS (48409968008/48409968026/48409967933/48409967890). [Windows job](https://github.com/michels-lab/ShiftMe/actions/runs/48409967890/job/148682542337). Claim released with [structured handoff](https://github.com/michels-lab/Michel-Software-Standards/commit/0bbbe81b920515b2d5e523181658440a26ec0e0c), no active claim: true. MASTER_SYNC_BLOCKED: #189 passed exact governance CI 48410322729, but GitHub rejected merge (405, base branch modified); reconciled again at 76f2b9a0cf6a1e7278faa1bce5b09a622cb9d7e9. New exact validation/merge receipt pending. [Central PR #189](https://github.com/michels-lab/Michel-Software-Standards/pull/189). 30% (3/10); no release or physical acceptance.

## 2026-12-09 — Horizon approved identity and rendered QA

**30% → 40% (4/10), M04 verified.** Owner selected Option A — Horizon. [Master #199](https://github.com/michels-lab/Michel-Software-Standards/pull/199) merged `af35ea2d17ba218aa1f0e9f94f55d9adcb169425`; exact SVG Git blob c30f0f49422138e621dcc8a9de625e738dea2a5e and 256px derivative verified. [ShiftMe #25](https://github.com/michels-lab/ShiftMe/pull/25) candidate `e8869771a216a81eb21b3d3dbe052b82e66d72bf` 4/4 SUCCESS (48416155947/48416166565/48416166416/48416166456); merged `9ba9f4915c79c8c646ea773ee0cf7676ee22bb23`. Windows [job](https://github.com/michels-lab/ShiftMe/actions/runs/48416155947/job/148704680237): 120 tests, 2 skipped, actual About layouts, seven-size ICO and asset integrity. [Packaged job](https://github.com/michels-lab/ShiftMe/actions/runs/48416166456/job/148704717947): four Home/About captures and canonical rendered gate, normal extracted executable, artifact digest d21aa65724f7f6dd678f948338131cfeef8bc33635b0a582857a2a0798924b7e, existing profile/repair/startup regressions PASS. Horizon on Home, window and native tray; executable icon and Setup source use generated ICO; actual Setup not built because legal approval absent. Vector is a faithful editable reconstruction, not pixel-identical to concept raster; no silent redesign. First candidate exposed CRLF hash mismatch; fixed exact LF checkout and fail-fast build. No release, actual installed upgrade, owner physical acceptance or Android. Post-merge CI at observation: 48416514385 in_progress/pending; 48416514392 in_progress/pending; 48416514301 completed/success; 48416514605 completed/success. Master progress synchronization separate from verified brand registry.

### Post-merge confirmation — Horizon

#25 exact main `9ba9f4915c79c8c646ea773ee0cf7676ee22bb23` passed 4/4 (48416514301/48416514605/48416514392/48416514385). Claim released with [handoff](https://github.com/michels-lab/Michel-Software-Standards/commit/8434783ad0876f4c29f357d772a501eb81efad43). MASTER_SYNC_BLOCKED: #189 reconciled to 40% at a5b9e36e70524d43d5c6a21771ec0dea3d3b2613; current mergeability false and governance CI 48416929646 completed/success. Canonical brand #199 already integrated; only progress dashboard remains pending. 40% (4/10); no release or installed Setup acceptance.

## 2026-12-09 — Approved ShiftMe EULA v2.0 and actual Windows Setup

**40% → 40% (4/10)**. Owner expressly approved canonical SHA-256 b25895f48ec26b4b25517ae6351b30af32f0bcf208ea13638c3be8427a81d30c and both translations for public repository integration. Actual master template #203 at 08f38df5abe1a2c4a71a2f5d1043842964f8a660. [#26](https://github.com/michels-lab/ShiftMe/pull/26) candidate `a448b2c44edacc82b1f474de8fd7e32cc17c04e8` passed all five runs 48425493345/48425505905/48425506137/48425505982/48425505995; merged `b739a7da360c7c2ccc86335c652600128d09f161`. Windows CI 120 tests, 2 skipped. [Actual Setup job](https://github.com/michels-lab/ShiftMe/actions/runs/48425505995/job/148737908122) logged APPROVED_LICENSE_INPUT_PRESENT, THIRD_PARTY_NOTICE_COLLECTION 5 74, SETUP_BUILD_PASS and INSTALLED_LIFECYCLE_PASS 281776a0c41d499f6a7575ea2b86bcd291302e4fac7e7a99a3aee728224793e9, LOCALIZED_WIZARD_PASS english and spanish. [Evidence artifact](https://github.com/michels-lab/ShiftMe/actions/runs/48425505995/artifacts/16343843380) contains actual localized wizard captures and installed lifecycle proof. All three legal files installed and hash checked. Silent install/launch/same-version reinstall/uninstall preserved profile and startup ownership; actual wizard text exactly matched selected language, Next blocked until accept, enabled after accept, cancellation before copy. Interactive end-to-end installation/shortcut selection not exercised; same-version reinstall not upgrade. Collected upstream notices from actual build environment and native binary inventory, not full redistribution clearance. No release/signing, owner physical acceptance or Android. Exact main observation: 48425797923 in_progress/pending; 48425797990 in_progress/pending; 48425798045 completed/success; 48425797907 completed/success; 48425798020 completed/success. No persistent reservation under current protocol; prior master dashboard #189 blocked, no unrelated row changed.

### Post-merge verification — approved Setup

Exact main `b739a7da360c7c2ccc86335c652600128d09f161` 5/5 SUCCESS: 48425798045/48425797907/48425798020/48425797990/48425797923. [Main Setup job](https://github.com/michels-lab/ShiftMe/actions/runs/48425797923/job/148738955111) confirmed the approved license digest, both localized wizard checks and actual installed lifecycle. Setup SHA-256 `348671998765f6d49a18151587f77db62103e16458934bfa3e27f3fa311b0e02`. No stable release; 40% (4/10) pending installed power/resume, cross-version update, complete third-party review, interactive end-to-end installation and physical acceptance.

## 2026-12-09 — Six-image convergence and installed runtime Granada

40% → 40% (4/10). #27 exact candidate `6355a090de960d81e177e4bd2ba401ba5328dc6e` passed five workflows 48432402090/48432402065/48432402043/48432401995/48432401950; merged `973da76fe9767e9f7b08db54dd22ac5b6f150f32`. Six editable phases, safe historical four-image preservation and full archive/gallery migration integrated. Native runtime and File Steward main passed at initial observation; other exact main workflows pending. Follow-up candidate: version 0.2.0, GUI-thread immediate coalesced native reconciliation, installed startup and opt-in/paused native-message wallpaper tests, interactive accepted Setup. Candidate CI required, no claim of physical sleep/login, release, or signing. No independent analyst execution. Master dashboard reconciliation pending.

## 2026-12-09 — Installed lifecycle integration and public update discovery

#27 post-merge exact 5/5 SUCCESS (48452368576/48452368506/48452368497/48452368479/48452368416). #28 exact candidate `3bbc901f3116e143086c331b9de76fa26f91742e` 5/5 SUCCESS (48453138294/48453138105/48453138099/48453138035/48453138009), integrated `9f0f2b0ada9cbe731cd461d58257ef213987f217`. Actual installed startup/native message/wallpaper readback and pause protection, accepted interactive English Setup, and real historical 0.1.0 to 0.2.0 upgrade gate PASS. Candidate update discovery adds public origin-bound bounded stable metadata, optional local consent, nonblocking throttled startup/resume/manual check and fail-closed installer verification with independent signer pin. No production signing identity, automatic download/install, release or owner physical acceptance. Master reconciliation blocked by concurrent central HEAD movement. 40% (4/10) pending remaining acceptance.

## 2026-12-09 — Granada Grande convergence checkpoint

40% (4/10), unchanged. #27 and #28 exact candidate/main PASS; #29 stable update discovery merged `e24b90dccced8c35aeeabe80de1833d2da24420f` candidate 6/6 and exact main 6/6 PASS (48455070936/48455070878/48455071015/48455071033/48455071036/48455070942). Public metadata check is opt-in for automatic discovery; no download/install without approved signer. #30 native PE provenance initial 4/4 PASS, reconciled against #29 at `85dd94f730e97d8c81008a0eace8ea45522d1ecd`; exact CI pending at checkpoint. Native identity/import evidence is not third-party redistribution clearance. Central #189 reconciled at `f4dd881c79aefc9269f767361964f0e333c5c38e`; MASTER_SYNC_BLOCKED until central merge verified. No physical owner acceptance, independent analyst execution or stable release. Local DNS unavailable; actual Windows checks ran in GitHub Actions. Windows-first gate remains.

### Final integration checkpoint

#30 reconciled exact 4/4 PASS (48455117652/48455117787/48455117618/48455108376), merged `4fff382611612304f4344ce06f3b39c54bef2ca7`; exact main runs 48455491933/48455491866/48455491857/48455491914 in progress at observation. Master #189 exact governance 48455375518 PASS, merged `f375a68bdc2dfe5db4b6126cd39ba8ac4beb907d`; 40% verified in central main dashboard through #29 checkpoint. Post-merge master governance 48455500220 pending; central evidence refresh for #30 remains. No stable release or physical acceptance.

## 2026-12-09 — Verified update preparation Granada candidate

40% (4/10). #30 exact main 4/4 SUCCESS (48455491933/48455491866/48455491857/48455491914). Implement explicit local signed installer staging, verified independent pre-update library export, cancellation and exact profile/backup revalidation after normal app exit, interactive handoff protected against write/delete. No production signer approved; real signed handoff unavailable. Candidate tests pending. No Android, release or physical acceptance. No analyst log in observed tree; independent native redistribution review remains recommended.

### Signed update preparation integrated; monitor candidate

#31 corrected candidate `39079797786006d240ebed92e65e3063f89668ab` 6/6 SUCCESS (48469733104/48469732752/48469732747/48469732737/48469732680/48469725849); merged `569b6b75d0eb314f32ae30fa754345a4b2675820`. Reconciliation protects exact library-content identity as well as archive digest and prevents backup inside installation; no production signer approved. #32 optional per-monitor rendering and native IDesktopWallpaper topology/readback, rollback, portable settings and mixed geometry tests, reconciled with #31. Candidate QA pending. Physical owner device, signed update and redistribution clearance remain pending. 40% (4/10), no release.

### Native test isolation

#32 first candidate `e3935e92` native run 48470054389/job 148891707783: real IDesktopWallpaper topology count 1 and per-monitor readback PASS; earlier SPI six-phase readback later failed exact RGB comparison. Retained strict exact-pixel criteria; isolated COM test in separate hosted VM and added bounded 5-second readback convergence for legacy SPI, exact-source checkout. New candidate CI required. Synthetic mixed geometry is not physical multi-monitor acceptance.

### Windows path and compact layout correction

Reconciled candidate 6e265de1 Windows job 148892331789 failed because cache path protection compared unresolved aliases and pruned an active generated file; compact Home also clipped a status control after the monitor button. Resolve existing paths and use same-file identity for native readback, never prune active cache aliases; compact button padding and preview sizing reserve full control/status area. Separate native jobs on b72d2a2e run 48470395027 both PASS. Re-run exact successor, do not merge failed candidate. #31 exact main 6/6 PASS (48470085075/48470083974/48470083926/48470083925/48470083904/48470083884).

## 2026-12-09 — Granada Grande: per-monitor integration and bilingual installer convergence

**40% → 40% (4/10).** #31 exact corrected 6/6 candidate and 6/6 post-merge PASS; `569b6b75d0eb314f32ae30fa754345a4b2675820`. #32 exact corrected candidate `8a8a80984fce7a99820ee43a2e9bf1cf9bfa61d5` 6/6 PASS (48470630109/48470630076/48470630001/48470630047/48470630081/48470623090), integrated `2c13489849cd333587a075d6cb1884e3af17e2d6`; Windows 156 tests, 3 skips covered by separate native jobs, actual IDesktopWallpaper one-monitor readback/restore job 148893636089; mixed landscape/portrait, rollback and path alias regressions passed in synthetic fixtures; real mixed-monitor hardware not exercised. Exact main observation: 48470975416 completed/success; 48470975422 completed/success; 48470975401 completed/success; 48470975428 completed/success; 48470975427 completed/success; 48470975536 completed/success. #33 initial candidate `d762752619dca1bfb123a0d34c6934eae940368b` 3/3 PASS (48470830691/48470830711/48470830718). Actual Setup job 148894307962 logged INTERACTIVE_INSTALL_LAUNCH_SHORTCUT_PASS english False and spanish True, both localized EULA cancel checks, actual installed launch/uninstall and verified desktop/Start menu link targets. Native inventory 74 files, 30 exact source matches, no unresolved/ambiguous PE imports; not legal clearance. Reconcile #33 on #32 main; exact successor tests required. Master PR #215 pending. No production signer, physical owner acceptance, release or Android. No independent analyst execution; recommend independent native/static redistribution review.

### Final product integration — #31–33

40% → 40% (4/10). #31 signed update preparation and #32 individual monitor fit/fill integrated, exact candidate/main 6/6 each. #33 reconciled exact `8e85f69a1db66c3c99449e2832320f2a342eeb31` 3/3 PASS (48471320450/48471320526/48471320893), merged `26235d6e4bdcbf1649d671dc76bb0009ed9137c9`. Actual hosted Setup job 148895964029 logged LOCALIZED_WIZARD_PASS English/Spanish and INTERACTIVE_INSTALL_LAUNCH_SHORTCUT_PASS English false/Spanish true; Setup digest 9f73db83b883ace0d6eeee6a609fab3a00756dd1c8fc1f0a82c3a4b67e962902. Exact main observed 48471616548 completed/success; 48471616527 in_progress/pending; 48471616653 completed/success; 48471616604 completed/success. Corrected stale README/runtime/packaging docs. No production signed handoff, legal clearance, physical acceptance or release; no Android. Issue #4 corrected to six images and physical mixed-display acceptance; #6 kept open. Master #215 pending reconciliation.


### Granada final receipt — 2026-12-09

PR #33 exact main `26235d6e4bdcbf1649d671dc76bb0009ed9137c9`: all four workflows completed successfully (48471616548, 48471616527, 48471616653, 48471616604). PRs #31–33 are merged, with 15 final candidate workflow passes and 16 exact main passes. Central [PR #215](https://github.com/michels-lab/Michel-Software-Standards/pull/215) merged at `b9890c694d33674a5ca26d524deab13be037cad7` after governance run 48472026705 passed. Verified progress remains 40% (4/10); no release or physical owner acceptance. Pending production signer/feed, actual signed handoff, native/static redistribution review, managed shared contract public-copy authorization, and physical login/power/mixed-monitor/removable-media checks. Windows first; Android remains gated.


## 2026-12-10 — Windows Granada: batch editor, portable backup verifier and signature hardening

**40% → 40% (4/10).** [#34](https://github.com/michels-lab/ShiftMe/pull/34) candidate `efcadf8e2f431095193519c3786316af47af78b1` 6/6 PASS (48563508802/48563508655/48563508461/48563508454/48563508438/48563493039), merged `1eb602f00d7394f50ecf9db72f8fa5514e548f04` exact main 6/6 PASS (48564023764/48564023745/48564023727/48564023685/48564023668/48564023661). One-to-six explicit phase assignments, transactional off-GUI validation, swap/remove in draft; preserve originals, no automatic activation. [#36](https://github.com/michels-lab/ShiftMe/pull/36) candidate `c2aad81d3dd658a4030e9cbeb15f98bfff7b791f` 6/6 PASS (48564382625/48564382483/48564382554/48564382467/48564382740/48564363026), merged `5f5e56b3b457828559357350fb38468a74e3c296`; exact main observation: 48565241976 in_progress/pending; 48565241624 queued/pending; 48565241860 completed/success; 48565241889 in_progress/pending; 48565241778 queued/pending. Read-only selected/full portable backup verification, exact SHA and saved-profile comparison, no restore/pause. [#35](https://github.com/michels-lab/ShiftMe/pull/35) initial source/packaged/native/cross-version workflows PASS; actual ephemeral Authenticode step remained running, log unavailable. Changed hosted trust installation to noninteractive certutil and bounded step; current reconciled candidate `477ca1effa59dbd50813351aed374d93630c3546` requires exact CI. No production signer approval, physical acceptance, legal clearance or release. No Android. No relevant independent analyst log found in observed child/master tree. Central refresh pending.

### Final checkpoint: signed fixture diagnostic and central synchronization

Master [#217](https://github.com/michels-lab/Michel-Software-Standards/pull/217) merged `ed782460a58a102fa6359f49591aa5190470bceb`; governance candidate 48565857487 and main 48565973065 PASS. #36 exact main: 48565241976 completed/success; 48565241918 completed/success; 48565241889 completed/success; 48565241860 completed/success; 48565241624 completed/success; 48565241778 completed/success. #35 previous candidate `ead3237abd651b7b3e016d8248036a8a2794e72d` [signed gate job](https://github.com/michels-lab/ShiftMe/actions/runs/48565069707/job/149217484885): ephemeral cert creation/trust/signing/cleanup succeeded; Python Windows PowerShell signature verification exited 1 without surfaced stderr. Corrected candidate `3ef839c5a8d8d2709e234a8e4e91dea2b3a742bf`: absolute OS PowerShell path, UTF-16LE encoded command, fail-closed structured signature status, bounded stderr, regression tests. Exact candidate observation: 48566288232 queued/pending; 48566288188 queued/pending; 48566288514 queued/pending; 48566288222 queued/pending; 48566288200 queued/pending; 48566271975 queued/pending. Do not merge until exact QA passes. 40% (4/10), no release, no production signature or physical acceptance. Central checkpoint has prior candidate; updated exact SHA recorded here. Independent read-only review recommended for signature blocker and redistribution obligations.


## 2026-12-10 — Granada: native signed handoff, diagnostic, payload and installed tree

40% → 40% (4/10 verified). [#37](https://github.com/michels-lab/ShiftMe/pull/37) exact candidate `ff65569afc940b38bb978dcc22191bacae48acbd` 6/6 PASS (48570094845/48570094848/48570094739/48570094780/48570094852/48570081178), merged `6765016927b612d237e41f8e97759a3c36e63068`; exact main observed 6/6 PASS (48570897234:success/48570897222:success/48570897143:success/48570897207:success/48570897128:success/48570896863:success). [#35](https://github.com/michels-lab/ShiftMe/pull/35) exact candidate `2109d060319e25b508e521017899450fb425f125` 6/6 PASS (48571189347/48571189368/48571189565/48571189608/48571189548/48571167624), merged `1f582c9e9195ea35613cec53cff80cb67c73f123`; exact main observed 6/6 PASS (48572200577:success/48572200568:success/48572200559:success/48572200675:success/48572200526:success/48572200547:success). [#38](https://github.com/michels-lab/ShiftMe/pull/38) exact candidate `d62f40e694f7d29e62e0bb7c03898ec654c2cfd1` 4/4 PASS (48572304169/48572304221/48572304516/48572279963), merged `2615fe9016a5e0f29ae3bd43c1e05e32d8cf8ab6`; exact main observed 4/4 PASS (48572996208:success/48572996068:success/48572996121:success/48572996035:success). [#39](https://github.com/michels-lab/ShiftMe/pull/39) exact candidate `5f5bc9bfe883b0cd7e90ef4515de809e09415bc6` 4/4 PASS (48573101838/48573101716/48573101809/48573086587), merged `c3ed87d76f0174869620b350f0d578ed1916615f`; exact main observed 2/4 PASS (48573936189:in_progress/48573935771:in_progress/48573935840:success/48573935852:success). Native WinVerifyTrust verified leaf SHA-256, cached-only revocation, PE product/version and wrong pin/version/unsigned/tampered negatives, independent backup and protected actual signed Setup lifecycle with ephemeral fixture cleanup; no production signer. PowerShell failure removed and exact Inno ASCII padding handled. Embedded inventory 260 PYZ +155 base-library entries (305 stdlib/80 distribution candidates/30 product), not legal clearance. Exact tree 1,021 expected SHA/size-bound files +2 generated Inno lifecycle files, zero unexpected for candidate install/reinstall/upgrade and signed handoff; actual engine banner 6.7.1 separate from launcher PE resource. [Signed main job](https://github.com/michels-lab/ShiftMe/actions/runs/48572200559/job/149242967253), [exact tree candidate](https://github.com/michels-lab/ShiftMe/actions/runs/48573101809/job/149246206172), [upgrade candidate](https://github.com/michels-lab/ShiftMe/actions/runs/48573101838/job/149246205448). No production signer, physical acceptance, legal clearance, Android or release. Central #218 refresh pending; no persistent claim. Independent redistribution/production trust review recommended; no independent agent execution claimed.

### Post-merge confirmation

#39 exact main `c3ed87d76f0174869620b350f0d578ed1916615f` 4/4 PASS (48573935840/48573935852/48573936189/48573935771). Actual [Setup job](https://github.com/michels-lab/ShiftMe/actions/runs/48573936189/job/149249195315) confirms EXACT_INSTALLED_TREE_PASS INSTALL/REINSTALL, SIGNED_EXACT_INSTALLED_TREE_PASS, REAL_EPHEMERAL_SIGNED_HANDOFF_PASS; [upgrade job](https://github.com/michels-lab/ShiftMe/actions/runs/48573935852/job/149249193454) confirms expected 1,021 + 2 installer generated, 0 unexpected. All four PRs exact candidate and merged checks green. 40% (4/10); production/physical/legal gates unchanged.

### Central convergence

[Master #218](https://github.com/michels-lab/Michel-Software-Standards/pull/218) exact governance 48574665736 PASS, merged `ade3543be19c3161112671a38965da8b944c77a4`. Verified current ShiftMe row 40%, latest source c3ed87d7, all four PRs candidate and main PASS; other project rows preserved. Central post-merge governance 48574871769 queued at observation.


## 2026-12-10 — Six-phase interactive Windows preview candidate

40% (4/10) unchanged. Isolated branch `feat/windows-phase-preview-controls` from `e00673c7e1e99bc0b5f67e85dcdf718b3765a138`: current-phase following, next transition countdown (including wrap), explicit paused one-off application of a selected phase/collection/display mode without preference promotion, and accurate anonymous session journal outcomes. Incomplete historical collections, live/persisted automatic mode and changed settings block one-off application. Source/Tk regression tests added; no hosted result, merge, physical acceptance, legal clearance or release claimed at creation. Existing production signer/feed and redistribution gates remain.


## 2026-12-12 — Granada: Living Worlds delivery and direct Windows ZIP import

40% → 40% (4/10). #59 candidate `3e0610a61a0b5c14723681387d152f0424b6a0b6` 4/4 PASS, merged `023cfff26d460130dccf80fc2fe7cd860a8846a9`; exact main runs 48997958133/48997958124/48997958136/48997958093/48997958125 5/5 PASS. Offline six-phase gallery, verified delivery and portable integrity integrated. #60 candidate `c0c3bd7c600379b2e883f25797614fab479e33b7`: direct mixed native collection/ZIP import, bounded directory/member validation, digest-bound consent and no preference changes. [Source job](https://github.com/michels-lab/ShiftMe/actions/runs/48998306086/job/150708686688): 280 tests, 240 passed, 40 skipped, eight new regressions PASS. Native wallpaper run 48998306090 PASS; other Windows workflows 48998306065/48998306054/48998306036 and Windows CI job pending at observation. #52 remains draft and requires reconciliation; no competing UI redesign edited. Production trust/redistribution and other automated release gates remain; owner physical review is post-release under current master rule. No new artwork generated, no release or physical acceptance claimed. MASTER_SYNC_BLOCKED until central receipt verified on main. Source SHA 023cfff26d460130dccf80fc2fe7cd860a8846a9. Next verify #60 exact Windows runs, merge only if eligible, then converge #52 and central receipt.

## 2026-12-12 — Native ZIP integration and visual workspace convergence

40% → 40% (4/10). [#60](https://github.com/michels-lab/ShiftMe/pull/60) exact candidate `c0c3bd7c600379b2e883f25797614fab479e33b7` five of five PASS (48998306036/48998306065/48998306090/48998306054/48998306086), merged `592d14f064718260dc94b4f5509317397e644db2`. Main observed `2db3d872b9aad7e264f11cdbe7162697d8876085`; exact merge runs 49022717648 in_progress; 49022717644 success; 49022717592 success; 49022717619 in_progress; 49022717649 success; 49022717526 success. [#52](https://github.com/michels-lab/ShiftMe/pull/52) prior draft candidate `2567f009b50bfd455931e9aabf68041881e98bbd` five of five PASS (48995196947/48995196895/48995196969/48995196951/48995196906); reconciled non-force with current main in `40c96adc4876577cf76622b82e5b858ed8cf63d9` preserving ZIP import, dashboard timeline, searchable gallery, six-tile editor and catalog safety. New exact-head runs 49022840009 queued; 49022840012 queued; 49022840003 queued; 49022839994 queued; 49022840047 in_progress; 49022836320 in_progress. Still draft; no art approval, release or owner acceptance. Historical [#43](https://github.com/michels-lab/ShiftMe/pull/43) evidence retained on its branch and linked here; its earlier observations are not current status. MASTER_SYNC_BLOCKED: central receipt not verified on main; concurrent master progress receipts #257–259 observed, local DNS cannot resolve GitHub; use canonical connector receipt on fresh master base. Source SHA 592d14f064718260dc94b4f5509317397e644db2. Production trust/redistribution and outstanding automated Windows acceptance remain open; owner review post-release. No Android work.

### Exact-head confirmation and original-byte recovery

40% unchanged. #60 exact merged commit `592d14f064718260dc94b4f5509317397e644db2` **6/6 PASS** (49022717644/49022717526/49022717592/49022717649/49022717648/49022717619); #52 reconciled candidate `40c96adc4876577cf76622b82e5b858ed8cf63d9` **6/6 PASS** (49022840003/49022839994/49022840047/49022840009/49022840012/49022836320); #52 remains draft pending art, no catalog approval. [Eden X intake receipt](https://github.com/michels-lab/ShiftMe/commit/30ce4669f48eafb5dd1a5ae404e9e7441ebc44e6): two original PNGs (midnight candidate and rejected collage, 5,732,256 bytes) committed at `95b67cd1b1be42e8ad2574b1a489c48eded96481` and both read back via GitHub base64, exact byte equality, no LFS. Connector transport resolves artwork backup despite local DNS failure; no production art or release. Native Full HD, coherent dawn, art review and central reconciliation remain pending.


## 2026-12-13 — Living Worlds original intake convergence

40% → 40% (4/10). [#62](https://github.com/michels-lab/ShiftMe/pull/62) exact candidate f843c959416f17f636f17983181abd5f7de88c73: 4/4 PASS (49081336388/49081336435/49081336448/49081336411), merged 67c00a8bb1cb4b0b36c75069729e3512f13f2c0d; main runs 49081637492/49081637469/49081637482/49081637478/49081637511 queued at observation. [#63](https://github.com/michels-lab/ShiftMe/pull/63) candidate 8fad3b93253ac7c1965e1692c1c522490a6fbb76 introduces exact original intake recovery and direct verified preview packaging; [real pinned Git intake readback](https://github.com/michels-lab/ShiftMe/actions/runs/49081622712/job/150977714679) PASS, eight original PNGs reconstructed (including a split rejected collage), six regression tests PASS, receipt SHA-256 0f3784a97d98325eb84613530279a34e05271d6f60ff1695dc4fb904d49ec4ce. No selected alternatives, no fabricated phases or official packs. Other exact candidate runs 49081622693/49081622620/49081622709/49081622617 in progress at observation. #52 remains draft pending real artwork; no release or physical owner review. Local clone DNS blocked; authorized connector and hosted CI used. MASTER_SYNC_BLOCKED for this new source SHA until canonical current receipt integrated. Next: finish #63 exact checks, reconcile with main and central receipt, continue coherent native-resolution art.

## 2026-12-14 — Living Worlds original intake candidate

40% (4/10 recorded), unchanged pending milestone evidence. Baseline source 67c00a8bb1cb4b0b36c75069729e3512f13f2c0d: five hosted push runs observed success (49081637482, 49081637478, 49081637511, 49081637492, 49081637469); current main f8b0f530a6795486a6305b4583868fcc6dc538a0 is its report checkpoint. New isolated candidate automates explicit selected phase folder intake, content-addressed original ZIP including partial worlds, canonical audit, native preview packs/lots and independent receipt readback; rejects ambiguous, duplicate and unassigned originals and never writes official art or profile. Synthetic regression suite added. Local Git DNS unavailable; hosted exact candidate CI required. No new original artwork, remote binary backup, approval, stable release or Android work claimed. Central progress remains to reconcile after candidate validation.


## 2026-12-14 — Granada: exact intake convergence and selective Windows review

40% → 40% (4/10). #63 merged c53d14fd475ffafa220543984a3f13fa6c017777, exact main 6/6 PASS (49274455120/49274454957/49274454990/49274455139/49274455050/49274454896). #64 initial CI 49274389055 failed on both platforms because its test still used obsolete BACKUP constant after content-addressed filename migration; updated every use to receipt filename, made ZIP metadata deterministic and mandatory delivery digest validation, and added two regression cases. Corrected exact candidate 96345977ee86509273bfb9a0269c4bde933c6a68 5/5 PASS (49296909466/49296906772/49296906429/49296906294/49296900547), merged 438e036208dcd665660ab6070d0fe65df7bbbda2; post-merge runs 49297545754/49297545689/49297545670/49297545765/49297545775 ongoing at observation. #65 candidate 394319aa4c477d50425daf94e0994fdf8f2296e0 adds selective ZIP pack consent, source names, native vs render dimensions, and receipt-bound selected import; five PR workflows and one push CI queued/running at observation (49297458151/49297458198/49297458078/49297458221/49297458086/49297450524). #52 remains owner-held draft, no official artwork. MASTER_SYNC_BLOCKED: central #271 still based on older master and not integrated; current product source 438e036208dcd665660ab6070d0fe65df7bbbda2, reconcile one row on latest master. DNS clone still unavailable (confirmed); hosted CI and connector used. No Android, new artwork, independent external review, stable release or owner acceptance claimed.


## 2026-12-14 — Granada: complete collection exchange loop

40% → 40% (4/10). #64 exact merged 438e036208dcd665660ab6070d0fe65df7bbbda2 main 5/5 PASS (49297545775/49297545765/49297545670/49297545754/49297545689). #65 exact candidate 394319aa4c477d50425daf94e0994fdf8f2296e0 6/6 PASS (49297458078/49297458151/49297458221/49297458198/49297458086/49297450524), merged bf4127c1afafdb2f4b64c22d074881d42c3d3207. At observation five post-merge workflows passed (49327842354/49327842382/49327842869/49327842532/49327842417), source CI 49328253264/49327842263 ongoing. #66 candidate d5b2792ecf62cd87f944af29ba0fbc7f8d5ee4a7 implements native Windows multi-world share picker, exact original collection-only ZIP export, neutral settings, receiver-contract readback, failure-safe exclusive publication and six regression cases (five source, one Tk). Candidate CI pending (49328447728/49328448149/49328447617/49328447526/49328447676). #52 remains explicit owner artwork hold. No new art, Android, stable release, physical review or independent external review. MASTER_SYNC_BLOCKED: #271 prior exact receipt validation passed but base advanced; reconcile current master. Next: confirm #65 main and #66 candidate, integrate eligible changes, then production trust/redistribution and native artwork.


## 2026-12-14 — Granada: Windows session reconciliation

40% → 40% (4/10). #65 exact merged bf4127c1afafdb2f4b64c22d074881d42c3d3207 post-merge 7/7 PASS (49328253264/49327842382/49327842869/49327842532/49327842417/49327842263/49327842354). #66 candidate d5b2792ecf62cd87f944af29ba0fbc7f8d5ee4a7 6/6 PASS (49328447617/49328447526/49328447676/49328447728/49328448149/49328434819), merged b14ad0c5af759e5d24bb9fc30b070d4314392ef9; five main checks PASS at observation (49336331100/49336330906/49336330743/49336330612/49336330587), CI 49336646766/49336330736 ongoing. #61 progress checkpoint merged 1156c91662495cf6d0422691ca7e347163f28625 after exact candidate CI success 49328670589. #67 candidate ce07120ab5de606fd5a07c49a79d5b3da9ccf1c2 implements bounded native resume/display/unlock batching, current-session WTS registration with fallback, stale-work fencing, paused nonmutation and expanded installed native-message readback. Two source tests, one Tk regression, enhanced native and installed exercises. Exact native wallpaper 49336840229 and packaged 49336840272 PASS at observation; source/Setup/upgrade/push CI pending (49336840267/49336840215/49336840352/49336825918). No physical sleep/unlock, owner review, release, Android or new art claimed. M05 pending exact hosted evidence and physical observations kept separately per master; no milestone inflation. #52 explicit art hold unchanged. MASTER_SYNC_BLOCKED: #271 not integrated on latest master; central writes concurrent. Next: finish #67 exact candidate and integrate eligible work; production signing and redistribution gates, art hold resolution.


## 2026-12-14 — Granada: installer-owned lifecycle and update consent

40% → 40% (4/10). #66 exact merged b14ad0c5af759e5d24bb9fc30b070d4314392ef9 post-merge 7/7 PASS (49336646766/49336331100/49336330906/49336330743/49336330612/49336330587/49336330736). #67 exact candidate ce07120ab5de606fd5a07c49a79d5b3da9ccf1c2 6/6 PASS (49336840215/49336840352/49336840229/49336840272/49336840267/49336825918), merged dc43aa27d656737757a76527a1fd85980af6b961; post-merge 7/7 PASS (49350087555/49349787519/49349789023/49349788388/49349787679/49349787606/49349788044). #69 final candidate d2796e2317af0b2af8675460a5d6bb4ffa2ccfd6: SetupMutex owned by Inno Setup, startup checks before/after app presence, installer recheck before file copy, update consent scoped through file dialogs and final confirmation, revocation on pause/quit and staging cleanup. Earlier process-wait experiment superseded because old installed EXE/DLLs must exit before replacement; no candidate-wait claim. Three new regression tests (one native, two Tk), extended actual localized installer exercise attempts installed executable during second Setup and verifies cancellation. Exact candidate runs queued at observation 49350913036/49350913074/49350912760/49350913337/49350913194; production signer remains disabled. No physical login/sleep, stable release, Android, new artwork, or owner acceptance claimed. M05 evidence strengthened but not yet closed; review acceptance route separately. #52 explicit artwork hold unchanged. MASTER_SYNC_BLOCKED: central #271 prior governance PASS but concurrent master advances prevent integration; reconcile current base. Next: verify #69 exact QA; reconcile M05 automated evidence versus post-release owner review; finish production trust/redistribution.


## 2026-12-14 — Granada: M05 automated acceptance and verified release retrieval

40% → 50% (5/10), M05 Windows installed startup/tray/power-resume automated acceptance verified, denominator unchanged. The owner physical review remains pending post-release (M10, no physical sleep/login/unlock/mixed-monitor claim), per current master AGENTS 2026-12-12. Exact #67 main dc43aa27d656737757a76527a1fd85980af6b961 7/7 PASS; actual installed lifecycle run 49349787606 job 151867548281, Setup digest 2fe098fe516e8f3a274050d4126f40c9129348669406767d6dacc4993946228a; exact main Windows CI 49349788044 job 151867553938 explicitly passed native registry roundtrip, icon registration, activation event, native message dispatch, duplicate TaskbarCreated recovery, burst fence, tray pause and scheduler clock-jump regression. Actual installed native resume/unlock/display injection, opt-in wallpaper readback, paused nonmutation and background startup/duplicate/reopen/exit are exercised by that Setup workflow. This closes the automatable M05 milestone, not physical acceptance or release. #69 candidate d2796e2317af0b2af8675460a5d6bb4ffa2ccfd6 6/6 PASS (49350912760/49350913074/49350913337/49350913194/49350913036/49350893346), merged 4f3bdf0107edc0270085c619a02971b255dd9463; six main runs PASS at observation (49352330167/49352330288/49352330359/49352330294/49352330222/49352330258), redundant CI 49352588678 ongoing. #69 Setup job 151871632699 verified 1021 expected installed files, zero unexpected, actual bilingual installer and ephemeral signature fixture; 5 notice files, 74 native files, 30 exact source matches, zero unresolved or ambiguous PE imports; these are not full redistribution clearance. #70 final candidate dbca653d354d79d39627bd5a25ada1e61492e728 implements explicitly consented official release download with bounded HTTPS redirects, integrity, existing native trust and independent backup, cancellation and local-file fallback. Eleven new test methods (eight transport, two preparation, one Tk), extended real ephemeral signed Setup fixture uses local mock HTTPS transport, not live CDN. Exact candidate pending 49353032477/49353032436/49353032341/49353032384/49353032321/49353022099. Production signer/feed and complete redistribution review remain required. No public release, Android, new art, owner acceptance or physical review claimed. #52 explicit artwork hold unchanged. MASTER_SYNC_BLOCKED: central #271 previous governance PASS but main advanced; reconcile one row with 50% and unchanged denominator. Next: finish #69 exact main/#70 final QA, integrate eligible candidate; production signer/feed and redistribution, coherent art.


## 2026-12-16 — Granada: verified release retrieval integrated and Windows distribution integrity

50% → 50% (5/10). #69 exact main 7/7 PASS (49352588678/49352330294/49352330258/49352330359/49352330167/49352330288/49352330222). #70 exact PR/push candidate dbca653d354d79d39627bd5a25ada1e61492e728 had 6/6 successful workflows (49353032436/49353032477/49353032321/49353032384/49353032341/49353022099); the historical portable workflow used the PR merge checkout, corrected in #71 rather than misrepresenting that screenshot as exact-head evidence. #70 merged 3053f9c9892b4bc99eca10815f6eb5cd358537ae; five post-merge checks PASS at observation (49859182355/49859182602/49859182487/49859182538/49859182489), source CI 49859182415 and 49859403976 pending. #68 progress checkpoint merged ef2749c0ac844e93e6f7b3217add43a055a4914a after candidate 49353286067 PASS, and main readback confirms M05 50%. #71 candidate 8dc6696cf775d3ce912ebb9bf576bdeec68e70e7 introduces pre-Setup exact native/embedded/notice evidence consistency, review-gap enumeration, installed/reinstalled/signed/extracted readback, and portable actual checkout identity check. Seven new source regression methods. Nine changed files; 265 additions. Candidate runs observed 49859774165/49859774078/49859774083/49859765892 pending; no result inferred. Evidence integrity is not full redistribution clearance; signer/feed remain unapproved and #52 artwork hold preserved. No release, Android, new images or physical owner review. M05 remains verified automated, physical owner review M10 PENDING POST-RELEASE OWNER REVIEW. MASTER_SYNC_BLOCKED: #271 prior receipt governance PASS 49353418539 but concurrent central HEAD moved; reconcile current row. Next: finish #70 main and #71 candidate hosted evidence, resolve actual native/static redistribution obligations and production trust, coherent art hold.

## 2026-12-16 — Windows multi-monitor recovery and official Setup naming

50% → 50% (5/10). M05 verified. Windows distribution integrity #71, versioned Setup discovery and signed verification #73, and multi-monitor interference recovery #74 integrated. Physical mixed-display and production update acceptance pending. #71 main 3e55caf1 passed five workflows. #73 main 5a0224e8ca77c723b6d614c869a2ef3327a9c0de passed six, including [actual install and disposable signed handoff](https://github.com/michels-lab/ShiftMe/actions/runs/49980525311/job/154060250542) with 1021 expected files verified. #74 candidate e7f217ccd30c2938100dfbb690a8e6961de66cfc passed six runs (49980722497, 49980722447, 49980722556, 49980722443, 49980722505, 49980700086), merged 4b28df1b704b32482bd5fc7cddff00db47a27cb6. The [hosted desktop](https://github.com/michels-lab/ShiftMe/actions/runs/49980722497/job/154060895252) had one monitor. Seven new simulated cases cover external selections, disconnection, mode changes, file replacement, pre-write interference and verification of the restored group. Local suite 347, 46 skipped. A concurrent change between a Windows read and write remains possible. Five December 13 original PNGs recovered and read back exactly at f174f91d, receipt be8b9d81 on the art branch. Three incomplete worlds, 13 missing slots, no art approval. No publication or device acceptance. MASTER_SYNC_BLOCKED at observation due to conflicting central #271.

## 2026-12-17 · Windows desktop conflicts and multi-display previews · #75

50% → 50% (5/10). Central #271 merged at 1e212819f2d50bcd38cf2e1af6adb0f821bf3e9b. The initial #75 candidate passed native readback but installed resume run 50090850264 timed out after the fixture changed the desktop. Synchronize injected changes with completed worker settlement and OS readback. Preserve conflict pauses, including across profile reload. Multi-monitor previews use the same fit/fill policy as application. Local 362 tests, 47 platform skips. Hosted results tracked on #75. Physical mixed monitors and production update acceptance remain pending.


## 2026-12-17 — Windows update connection and installer transaction candidate

Converged existing #75 only after its exact candidate bc608a2b826b7289400cad48443468ad3608e250 returned five workflows / seven jobs successful (50091604837, 50091604770, 50091604884, 50091604887, 50091604868); merged 841bc2b52ea49b5793d616ae120c21335479293a. Independent updater scope: common bounded HTTP response contract, timeout/stale-result isolation in native Updates panel, transactional download cleanup and exact PE numeric product/file version agreement. Local source tests on retrieved repository files; hosted candidate gate remains required. Production signer/feed, redistribution review and art hold remain unchanged. Windows first; no release or Android expansion.


## 2026-12-17 — Living Worlds ZIP read-only verification candidate

The independent verification action now accepts native collection lots, validates every six-phase package and exact envelope, and reports matched durable originals without importing or pausing automation. Tests cover all/partial/no matches, damaged derived/original files, busy and missing profiles, cancellation, invalid embedded packages, and coherent prefixed ZIPs. Combined local source test suite including #75/#76 and this candidate: 374 cases, 48 platform skips, 326 executed successfully. Exact hosted gate remains required. No artwork catalog change, no release claim.


## 2026-12-17 — Granite: exact candidate release intent and owner decision

50% (5/10), unchanged until verified milestone evidence. #76 merged `6d774ce4149c4d8703d881b282a1f6f3c1918fb5` after five exact candidate workflows passed, and all six post-merge workflows passed. #77 merged `53756928ad362f9b22427accd467ce8ed4ae8bab` after five exact candidate workflows passed: read-only six-original ZIP lot comparison against local durable gallery without changing preferences. Personal release policy, same-Setup QA and scoped publisher are candidate code; do not infer success or publication from this commit.


## Windows personal stable publication — owner decision, 2026-12-17

Michel directly requested publication and removed the commercial signature and independent redistribution-review **publication blockers** for personal-use Windows v0.2.0. This supersedes earlier hold statements for that release only. It is not legal clearance or a commercial distribution authorization. Retain the approved bilingual EULA, upstream third-party notices, exact native evidence, SHA-256, source-bound real Setup install/reinstall/upgrade/uninstall checks and actual installed Home/About captures. Publish the exact tested unsigned Setup only from main, with a stable tag, versioned executable and checksum. Windows may warn about an unknown publisher; automatic or in-app installer execution remains disabled without an approved trusted signer. Independent review, production trust, physical owner review and Android remain separate outstanding work, not pre-publication blockers for this specific personal Windows release. No release is claimed until public assets and tag are read back.

## 2026-12-18 — Living Worlds 19 personal collections
Owner explicitly authorized integrating the recovered selection as usable personal collections. Combined December 12 v15 (109 phases) and verified December 13 intake (five missing phases); all 114 exact selected PNG bytes and unique decoded pixels recovered. 19 native packs and four flat ZIP lots generated and verified with the product's existing intake/export and independent delivery verifier. No rejected alternatives selected; native Full HD/camera continuity and official approval are not claimed. Source revision manifests and selection bind the original SHA-256 values. Dedicated personal payload and explicit gallery action reuse the existing receipt-bound, library-only selective import; official catalog gate remains unchanged. No release or owner-device acceptance claimed. Windows CI and merge pending until exact candidate gates pass.

## 2026-12-18 — Granada: recover exact Windows candidate #79

50% → 50% (5/10 accepted milestones). Prior PR head 9c4bc487e7a390009dd43fc30819edd42eddbbcb: native wallpaper readback 50343855626 PASS, Windows source UI 50343855665, packaged capture 50343855712, installed lifecycle 50343855637 and upgrade 50343855943 FAIL. Root fixes: byte-bound LF manifests under autocrlf (19 checked), one common candidate build route including actual Setup, restore historical baseline command, fixed header/footer and measured image well, measured About height without modifying canonical portraits, actual installed/portable gallery selection with six exact original hashes and unchanged saved settings. Local 389 tests, 339 PASS, 50 platform skips. Prior independent analyst material: no applicable fresh independent review located; first observed failure group has concrete root causes, no independent run claimed. Replacement exact-head Windows gate pending. Keep personal catalog distinct from official art approvals. No release authorized for new version; no physical acceptance claimed. Master receipt reconciliation pending.

## 2026-12-22 — Operación Granada: Windows v0.2.1 candidate recovery
Exact PR #79 predecessor e1a2ccfcabb618d2f5e0d2a492139b34840bd835:
actual wallpaper readback and cross-version upgrade passed; package and Setup
verified 19 bundled personal worlds and six originals selected without changing
settings, but About mapping and a fixed preview-size assertion prevented release.
Separate user-facing dialog opening from native event-settled layout QA; preserve
real geometry checks, responsive well fit and contact controls. Release staging
now requires 19 worlds after INSTALL and REINSTALL, six verified original bytes
(by hash), unchanged settings, and the installed gallery screenshot digest.
Owner requests Windows release v0.2.1 on 2026-12-22. Commercial signing and review
are not prerequisites for this personal-use release; install proof remains required.
Progress 50% (5/10) pending replacement exact-source hosted results; no release claim.

### Exact 973cfbd follow-up: packaged size contract
Four exact candidate workflows passed: 51179600923 (391 cases, 387 pass,
4 skips), 51179600884, 51179600822, 51179600912. Setup 51179600818 verified
19 collections after both INSTALL and REINSTALL, original hashes, actual
Home/About, complete lifecycle, both localized wizard flows. It failed only at
signed handoff metadata: the 250 MiB cap predated the included artwork
(337765892 bytes of world payload; 382994888 bytes total bundle). Raise the
bounded common ceiling to 512 MiB, fail early at build and release stage,
verify >250 MiB and exact boundary metadata, preserve hashing, deadlines,
origin checks and disabled unapproved signing. Exact replacement CI pending.

## 2026-12-22 — v0.2.1 exact release and next Windows Granada
PR #79 merged at 5c849dd1117fd0d38a9212b0cec313cb675933b8, all five
candidate gates passed, all six main workflows passed. Public release
v0.2.1 verified by 51183294041 job 158090281827; Setup 335625971 bytes,
SHA-256 7a0875fe997ba5d8ea4e04689bf17992109e2de4482547d1e9fb3399c937fd4c.
Master progress receipt #294 integrated 1e0c84b4b4f4ac85a699443840bf39c8f2407c67.
Next owner-authorized v0.2.2 candidate: read-only visual included-world browser
with search, six verified phase thumbnails and explicit choice; background
one-at-a-time cancellation and stale-result fencing; existing selection
transaction reused. Real packaged/installed browser capture before selection,
profile nonmutation proof and source-bound screenshot required for release.
Initial client geometry fits usable work area. 50% (5/10), no new milestone,
no physical owner acceptance claimed. Exact replacement gates pending.


## 2026-12-24 — Dashboard and library workflow
Baseline: v0.2.2 public installer, verified release source d20a76cf3c9c140bbf02270f0837965c4323f374.
Separate Ambiente and Biblioteca y respaldos navigation; preview-specific apply action;
staged/invalid schedule status; grouped collection, backup and maintenance actions;
shared visual tokens, selected navigation and keyboard paths. Existing six-image original
collection and profile operations unchanged. New Windows UI regression exercises both
viewports, page bounds, navigation without persistence and retained edits. Packaged capture
adds library at both viewport sizes. Exact Windows CI and rendered review pending;
no new release intent, no milestone increment.


## 2026-12-29 — Authorized v0.2.3 final candidate
Previous exact PR #82 head 5ac75403a744556d3a654d9c714f0629bafb373b: packaged
51656489720 and installed 51656489729 failed at world browser foreground;
Windows test 51656489817 exposed 111px preview host at compact width.
Fix from source: independent Ambiente/Programación/Biblioteca workspaces with full
preview allocation and retained staged edits, explicit browser focus, work-area
placement and verified titlebar fallback for hosted foreground, mandatory
eight real installed captures (four surfaces, two viewports); release receipts
reject missing changed surfaces. Owner explicitly authorized publication of v0.2.3
on 2026-12-29 conditioned on all automated product gates; no publication yet.
Local suite: 398 total, 346 PASS, 52 environment skips.

## 2026-12-30 — Stable v0.2.3 and gallery search Granada

**50% → 50% (5/10).** [v0.2.3 stable](https://github.com/michels-lab/ShiftMe/releases/tag/v0.2.3) publicly visible as Latest with installer, checksum and release evidence at source `868d619599278b858b716b0db180c968a3af79f7`; 320 MB Setup digest reported by GitHub `0f2b14bd16b5c56d62388c5dba743a0609d2baeca81efbf78a9d924379a44bae`. Exact native, portable, upgrade, source and governance runs 52727593414/52727593211/52727593199/52727593262/52727593341 passed; approved Setup job 163188682061 passed. Publisher job 163194643356 published after draft bytes verified; public readback API returned rate-limit 403 afterward. Anonymous browser confirmed release/asset metadata, not a separate full public byte download. No republish. [PR #89](https://github.com/michels-lab/ShiftMe/pull/89) previous candidate `01bb9017` 4/5 passed, portable navigation screenshot failed. New candidate `aced614785ab37e5a1bcfe84c6767bc094521ed0` adds accent/case-insensitive gallery search, sort, keyboard navigation and selected-world continuity; bounded visible-render retry retains original pixel threshold; rate-limit-only metadata fallback retains anonymous canonical asset byte verification. Nine local personal-release tests PASS; syntax compilation PASS. Exact candidate runs 52730467776/52730467756/52730467848/52730467862/52730467839 running at observation. Not merged, no new version until gates pass. M06 signed production feed/updater and physical owner QA pending; no Android changes or external agent execution. MASTER_SYNC_BLOCKED: master receipt pending canonical validation/merge; not a development/release hold.

## 2026-12-30 — Granada rendimiento, DPI y arranque v0.2.4

50% → 50% (5/10), Windows first. v0.2.3 remains the public stable release. Candidate is based on gallery PR #89 exact head aced614785ab37e5a1bcfe84c6767bc094521ed0 (5/5 hosted workflows PASS); issue #91. Single retained verified preview, hidden/other-page cancellation, generation fencing, same-size reuse and size-only replacement without clearing the current frame. Explicit content/repair/native display invalidation refreshes the preview. Scheduler, tray and OS wallpaper transaction remain independent. System DPI awareness initialized before Tk; physical mixed-monitor DPI changes intentionally remain unverified. Real foreground startup with approved studio/product assets, actual jobs/progress and no cosmetic wait; background startup stays hidden. New Windows smoke observes normal startup, records native restore state latency and DPI awareness; a missed fast-startup screenshot is reported, not a fabricated render. Real Tk tests cover repeated hide/restore and splash widget bounds. Local syntax compilation and 31 focused tests PASS, two Windows UI tests skipped; Xorg local socket unavailable; hosted Windows exact-head QA required. No claim of reduced physical CPU/GPU/RAM, actual physical mixed-DPI acceptance or published v0.2.4. Master sync pending canonical receipt; not a development hold.

### Exact candidate convergence — 1245dfb6
Connector source mirror: 411 total, 356 PASS, 55 native/Tk platform skips, zero failures after recovering exact .gitattributes in scratch Git. Source hosted job 163683832932 PASS; native wallpaper 52873295793 PASS; portable actual 52873295867 PASS (9 screenshots, installed worlds and native restore awareness); cross-version upgrade 52873295825 PASS. Exact installed 52873295809 failed on real foreground ownership before world-browser screenshot, no publication. Root correction: build owned browser withdrawn, present after layout, map-aware focus, title only after presentation, cancel focus callback on close; retain strict native screenshot/foreground assertion and add real Tk focus assertion. New candidate checks pending. Canonical master progress receipt #332 local validator PASS but hosted governance run 52873693097 failed twice with missing job steps and logs (404); MASTER_SYNC_BLOCKED, not a release gate. No physical review claimed.

### Native reconciliation contract — full Windows suite
First exact Windows run 52873295887 finished 411 tests (406 PASS, 4 skips,
one failure): the retained-preview contract intentionally changed the native
display/session refresh to `show_preview(force=True)`; the existing burst
assertion still expected the old no-argument call. Keep the one-call requirement,
wallpaper epoch, pause, timer and journal assertions, and verify the explicit
invalidation. Add pure coverage for hidden invalidation with deferred refresh
and subsequent reuse. Exact replacement CI required; no release bypass.


### 2026-12-30 — Granada release evidence convergence

50% → 50% (5/10). Exact prior head ceef3a69: CI 52874856549 PASS (Windows
412 tests: 408 PASS, 4 skipped), native wallpaper 52874856572 PASS,
packaged actual 52874856560 PASS, upgrade 52874856578 PASS.
Installed 52874856556 actually completed install, launch, two-viewports,
reinstall, uninstall, profile preservation and startup cleanup; localized
wizard and upgrade PASS. Stage failed because its fixed eight-shot matrix
rejected the additional actual splash. Artifact 18293511057: all nine
installed PNG hashes independently matched their manifest and the Setup hash
binding (6a81b53c2710c9135d33fce75fc807eb8a421e666f784e8e5ff804f0df733f1c).
The root correction retains all eight required workspace/viewport pairs
exactly once and separately records captured or missed-fast-startup;
rejects missing, duplicate, contradictory, wrong-artifact or unexpected
capture records. Existing actual file hash validation remains mandatory.
New validator reproduced success against the archived nine genuine captures
with the previously absent observation field derived solely for regression.
Local source mirror 413 tests: 358 PASS, 55 native/Tk environment skips.
No production artifact claimed; exact replacement CI and publication pending.
Native restore-state times in prior hosted evidence: 13.63, 10.71, 12.64 ms
at system DPI awareness 1 / 96 DPI; not first-paint, physical DPI or resource
measurements. Master #332 pending governance; no release bypass.


### Granada visual convergence — actual installed workspace paint

50% → 50% (5/10). Independently opened actual installed artifact 18293511057:
the startup and About captures contain the real approved identity; all six
home/schedule/library captures show erased controls, partial or stale
workspace paint despite valid byte hashes and prior global-variance/delta
gate. Do not confuse byte integrity with rendered acceptance. The precise
runtime versus hosted-compositor contribution is not yet isolated. Source
correction: keep shared home/schedule parent mapped, grid static children
once, change only the inner card, coalesce native whole-window invalidation
on mapping/geometry/page transitions, never synchronously force a nested UI
paint loop; ignore hidden windows and cancel pending callback on exit.
Capture waits for normal stable actual pixels plus independent expected
control-region palette ink; staging rechecks actual workspace PNG content.
All six original defective captures are rejected by the new check.
Synthetic negative and positive fixtures cover empty/stale/partial paint.
Local mirror suite 416 total, 360 PASS, 56 native/display skips; Windows
new native map/geometry and packaged capture still required. Prior
evidence-schema candidate eb2a5caa not merged, no publish; no manual
approval hold. Updated master receipt #332 local validator PASS; exact
governance run 52876914648 failed, MASTER_SYNC_BLOCKED.


### 2026-12-30 — Granada native preview kernel and rendered evidence

50% → 50% (5/10). Exact previous candidate 256f1fd9: hosted CI
52877819144 PASS (416 total, 412 passed, 4 skips); native wallpaper
52877819146 and actual cross-version upgrade 52877819190 PASS; portable
52877819183 and Setup 52877819172 failed in the stricter visual capture
check. Real installed artifact 18294461099 independently inspected:
Home compact and Schedule compact now show the complete UI, including
header, phase controls, six schedule inputs, checkboxes and actions,
unlike prior artifact 18293511057. Schedule right contained 7 separate
ink bands and 116 matching pixels; the original 220-pixel minimum
erroneously rejected those thin labels. Retain stronger independent
five-band minimum plus 80 pixels, confirm both new actual screenshots
pass and all six old incomplete screenshots still fail. Preserve failed
portable screenshots as diagnostics and report actual paint errors;
changes to workspace pixel validators now trigger both Windows workflows.

Performance root block: replace Python per-pixel nearest-neighbor
sampling with bounded native Pillow output and a separable raw BMP strip
box prefilter + Lanczos for large sources; no whole decoded large frame
allocated on system previews. Retain validated BMP and exact source
bytes, aspect, cancellation fencing, and no profile writes. Framed
fit/fill preview uses the actual allocated well rather than a fixed
560px intermediate BMP and decodes/frames once. Keep the full-resolution
wallpaper apply path, monitor framing, profile data and scheduling
semantics unchanged. Full fit/fill preview may still decode an original
image; no claim of eliminating all transient memory.

Reproducible diagnostic python -m tools.benchmark_preview, 8 isolated
iterations per synthetic kernel/well, Linux results:
960×540 at 560×350: 81.768 → 10.721 ms; at 1350×660: 251.800 → 1.609 ms.
3840×2160 at 560×350: 89.257 → 38.254 ms; at 1350×660: 546.135 → 66.217 ms.
Peak process RSS: 47.26 → 48.03 MiB for compact 4K, 47.26 → 54.12 MiB
for large 4K; historical full-decode prototype was much higher. These
are isolated synthetic worker metrics, not UI first paint, physical
Windows CPU/RAM/GPU, or user-device acceptance. Raw timing receipt:
docs/performance/2026-12-30-preview-kernel.json.

Local source mirror suite 422 total / 366 PASS / 56 display/platform
skips; syntax PASS, actual positive/negative screenshot checks PASS.
Windows replacement exact CI, all viewports, integration and official
publication remain pending. v0.2.3 still public; no new manual
authorization requested. Master #332 governance failure remains open.

### 2026-12-31 — Granada: investigate exact packaged paint, fix rendering lifecycle

50% → 50% (5/10). Previous exact PR #92 head
30e75d5649e3ac160f6b22995cc6886eaa9a646b ran all five workflows successfully
(CI 52879446659, native 52879446658, portable 52879446711, upgrade
52879446631, Setup 52879446649). Independently downloaded installed artifact
18294054342 and verified nine PNG hashes and Setup binding
54e3dad3808196aee4245f46304b83d39204be64bf9781f99db59aa8e206f154.
Portable and installed frames reproduce the same defects: Home wide
contains stale duplicate global controls and the compact card width;
Schedule compact loses automatic and monitor controls; Schedule wide
also loses left captions. Library and About were visually complete.
No evidence of user profile/data loss. Do not mistake workflow success
for rendered acceptance or ask for extra owner authorization.

Source-level rendering lifecycle: keep existing widget identity and stable
grid/pack geometry, coalesce a resize burst into one repaint after geometry
settles, invalidate/erase HWND tree and deliver native WM_PAINT, then queue
Tk exposure events for mapped widgets only (not hidden cards, unrelated
dialogs or minimized windows). No nested Tk.update, remapping, repeated
drag-time repaint, arbitrary splash delays or new persistent data mutations.
Capture now avoids changing keyboard focus unnecessarily, fences compositor
presentation with DwmFlush, and saves independent native child HWND geometry
alongside each actual workspace frame (including a failure). Exercise real
maximize/restore in addition to minimize/restore. The precise contribution of
Tk versus hosted compositor is not yet isolated; geometry evidence is
diagnostic, not a substitute for screenshots.

Reject stale header pixels, compact card not spanning the viewport, and
missing schedule heading, first/fourth phase labels, automatic checkbox,
startup checkbox and monitor action independently. New validation rejects
all six defective exact portable/installed captures; complete earlier actual
compact Home/Schedule and both Library viewports still pass. 426 local
tests, 370 PASS, 56 display/platform skips; 7 targeted tests PASS.
Replacement Windows gates and exact installed visual acceptance pending.
No Android, no final release until automated acceptance. Master #332
governance remains blocked; no claim of master synchronization.

Follow-up exact 2cbb63ece2381559e6f0f8345ce2cab9a9d17cf3: native wallpaper
53017215341 PASS, portable 53017215361 failed solely at compact Home
stability sampling (no missing control region). Actual diagnostic artifact
18351646183 reveals fully painted compact Home and native child bounds.
The prior candidate's copied header region matched compact pixels exactly
(mean absolute difference 0 in both portable and installed). The new
stability check measures only actual GetClientRect/ClientToScreen pixels:
invisible outer resize borders can include animated runner desktop pixels.
The original stability tolerance and all workspace content requirements
remain unchanged. Save consecutive failure frames and client difference
for diagnosis. Do not assert wide or installed acceptance from compact
Home alone.

Further exact diagnostic: installed artifact 18351806817 (2cbb63e, nine PNG
hashes verified, Setup digest 1f5404422e497ad7e326223ca7cce6e6d63bec6550feb337c783d2472432262a)
proves the header and both Schedule views are now complete, but Home wide
still contains a stale duplicate gallery button and compact inner controls.
Native geometry establishes a deeper cause: the hero card/right preview
well reaches x804 at width 840 while its child image, phase heading, phase
buttons and footer retain the compact x644 right edge. Actual gallery
button is already x677–804, so the old x517–644 copy is stale raster.
The next portable d09ff6c artifact 18352087389 passed its broad gate but
reproduced the identical Home wide issue; installed 18351736814 failed
client stability on compact. Same source repaint alone is insufficient.

Structural correction: collapse the nested gallery row into one card
grid and all Home heading, image, seven phase controls and footer actions
into one hero grid. Replace the nested frame/label preview with a single
fixed-request Canvas drawing surface: image geometry cannot affect the
layout, only its centered drawing item changes. The same application
buttons, settings, preview workers and data remain. Add native source
Tk test compact→wide→compact proving each right-aligned control shares
one geometry owner and reaches the allocated well's right edge; add
actual pixel checks for stale gallery button and rightmost Home controls.
All observed defective wide Home frames now fail; actual complete
compact Home and complete Schedule/Library remain accepted.
428 local tests / 372 PASS / 56 platform/display skips. An attempted
local X dummy display could not connect; hosted exact UI tests remain
required. No claim of solved wide rendering until new installed and
portable evidence actually confirms it.

### 2026-12-31 — Granada: structural Home verified; complete About visual acceptance

50% → 50% (5/10). Exact ebe0f15c35614745897a91cbcfc405647933a387 all
five Windows workflows PASS: 53019046384 native, 53019046307 actual Setup,
53019046291 CI, 53019046292 cross-version, 53019046311 portable. Downloaded
installed artifact 18352627918 and portable artifact 18352062355 (nine
PNG hashes each, exact source/artifact binding). Home now genuinely grows
to x804: preview [36,302,804,552], phase/chrome right x802–804, no old
gallery raster. Both Schedule and Library pairs complete. Actual branded
splash displays both approved logos. No claim of physical hardware
performance; installed preview uses intentionally tiny synthetic artwork.

Independent review found the wide About author/studio card blank in
both artifacts, though the existing broad image-variance gate passed.
Prior 2cbb63e artifact also has an empty compact About; its wide About
is complete. Thus this is not proof of a new Home regression. Root
layout change: one grid owner for the six identity widgets, no nested
author/studio subframes; align names and roles horizontally. Preserve
approved asset bytes, contacts, license viewer and accessibility.
Capture waits for actual stable complete About client pixels as for
other workspaces; no delay or test-only repaint in normal app.
Release staging independently requires both portrait and studio lockup
texture, author/studio text and contacts/footer ink. All three observed
blank identity frames reject; three actual complete frames accept.
Master prior receipt 172f24eb governance run 53019154878 failed; central
main remains 11986128. Exact replacement tests and stable publication
pending; do not request extra manual authorization.

Exact 5e3292c5bd098860d942b4ead51c3c6e8da7ba1c portable 53049477366 PASS;
artifact 18365022274: all nine PNGs hash-verified, both complete About
identity cards with five contacts; all Home, Schedule and Library
screenshots visually complete. Native wallpaper 53049477322 and actual
cross-version 53049477346 PASS. Actual Setup 53049477376 failed at normal
compact Home after maximize/restore. Downloaded actual 18364896716:
window 680x710, hero right x658; children retain the former large
allocation (preview x980, rightmost phase x978 and action x980).
This is a product layout defect, not a false-positive pixel threshold.
Do not publish that candidate.

Structural improvement: replace Home hero grid allocation with a pure
geometry model based only on current card width/height and current
control requested metrics. Direct child placement, one coalesced
layout on card/map/root resize, no widget recreation, no use of
previous layout dimensions. Centered image Canvas remains independent
of layout; native repaint follows the placement. Cleanup cancels
pending layout and removes phase trace. Pure geometry tests cover
maximized→compact→wide→compact, bounds and non-overlap; live Tk test
includes 1000→680→840→680. Packaged Home also rejects any native
visible child extending outside actual window; original strict pixel
gate remains. About improvement retained. Exact replacement pending.

Exact d264ff7fddb4c01e101b0a14188734690bb10e2c portable 53050450222
PASS, actual artifact 18364403711 nine verified PNG hashes and all
four surfaces complete at both sizes. Native children within 680/840
outer bounds (max x672/x832, including outer Tk client wrapper).
Native wallpaper 53050450195 PASS. Setup 53050450279 failure artifact
18363589707: geometry now genuinely corrected after maximize/restore
(hero right x658, preview/actions x644, right phase x642), BUT actual
pixels retain old preview fragments and ghost phase labels above correct
controls. Distinguish solved geometry from unsolved background composition;
do not weaken the existing pixel gate or substitute geometry for paint.

Replace Home hero's themed image-border frame with an opaque dedicated
Canvas backing surface. The existing real native controls become
persistent Canvas window items; coordinate and dimension updates use
one owner that invalidates each item's former and new bounds. No
widget re-creation, no new artificial delay or image/data change.
Native image preview stays independently centered. Use a solid native
border rather than the previous rounded nine-slice frame on this card.
Pure test proves resize reuses identical window items and reapplies
compact bounds. On failure only, retain independent HWND-specific
ImageGrab diagnostic in addition to the original unverified foreground
frame; never use diagnostic pixels to satisfy acceptance. Exact
installed and portable replacement verification pending.

### 2026-12-31 — Clean real installed render; Tcl interpreter lifetime

Exact a18ad0c installed 53051329540 and portable 53051329551 PASS.
All 18 screenshot hashes and associated artifact digests match; manual
inspection by the maintainer shows Home, Schedule, Library and About
complete at both viewport sizes with no previous Home ghost raster.
Native wallpaper 53051329587 and cross-version upgrade 53051329570 PASS.
CI 53051329582 fails in the real Windows UI suite with
Tcl_AsyncDelete (async handler deleted by wrong thread). Home Canvas
was holding Python children as dictionary keys; each child owns a
master reference back to Canvas, keeping Tcl alive after root destroy.
Index native items with Tcl path strings only; regression checks the
index does not own the child. Explicit owner-thread collection at
test boundaries retires interpreter callback cycles after test stack
unwinds and before a new worker starts; normal GC and all tests remain
enabled. Exact replacement pending. 50% (5/10), stable v0.2.3.

## 2026-12-31 — Granada Grande: startup and six-phase thumbnail preparation

**50% → 50% (5/10).** Official v0.2.4 publication was verified by the publisher [job 164303455218](https://github.com/michels-lab/ShiftMe/actions/runs/53059059223/job/164303455218). Owner reported fragmented initial paint and requested side-by-side official logos and reduced previews. [PR #93](https://github.com/michels-lab/ShiftMe/pull/93) exact candidate `0c869b1cddfe4fb60b6e68bff05cc181d07ce490` passed five workflows 53082451410/53082451543/53082451451/53082451532/53082451391; real Windows suite 434 tests, 430 passed, 4 skipped. Integrated `95883f6fae039de52c309860c4bd7cee7ee7de7d`. The new v0.2.5 candidate (functional checkpoint `b451a1fafd0c3ebe3c9b7711d886a485e9f9b81e`) prepares mapped transparent dashboard geometry before opaque reveal, defers session startup, adds 640/1350 pixel thumbnail tiers, idle single-phase prewarming and streaming digest-bound BMP reduction, with new native regression and Windows memory/CPU/first-observed-frame evidence. Exact replacement CI, integration and release pending. Local clone DNS failed; hosted CI is the validation route. No physical acceptance, no Android work, no new milestone. Master report reconciliation pending; previous MASTER_SYNC_BLOCKED evidence retained.

## 2027-01-01 — Granada: actual startup rendering and responsiveness convergence

**50% → 50% (5/10).** PR [#94](https://github.com/michels-lab/ShiftMe/pull/94) exact predecessor `c8906ef83f35a2a940edafeb7a59090f79cbe944` had 5/5 PASS (53094621844/53094621853/53094621905/53094621858/53094621882). Independently downloaded and checked 18 PNG hashes and exact source/artifact bindings from installed 18382979860 and portable 18383268223: Home, Schedule, Library and About complete at both sizes, first foreground dashboard nonblank, but both splash images were dark with white erased controls and no marks. This is a rendered regression, not a manual-review hold. Prepare logo objects before mapping, avoid layered alpha transitions on splash, invalidate native tree after mapping, use deterministic opaque progress track. Fast worker result is polled immediately, splash polls at 25ms rather than 100ms; normal archive default remains 100ms. Phase selection no longer invalidates collection revision or restarts a completed warm plan; explicit repair/native invalidation remains. Captures now require independent color and caption regions for both marks, reject the observed blank screenshot, distinguish missed foreground from a persistently invalid splash, and test first Home control paint; release stage revalidates actual installed splash content. Local 33 focused assertions passed, 7 real Tk tests skipped (no display); compileall PASS. Previous Windows benchmark artifact 18382914571: synthetic 4K original 58.581ms, streaming cold 86.618ms, warm 4.005ms, exact pixel parity; not whole-app or physical first-paint measurement. Replacement exact Windows evidence pending. Latest official public version v0.2.4. No Android or physical device acceptance. Master sync deferred, not a product hold.

### Procedural Horizon rendering — independent functional optimization

While Windows CI for 1ea74d65c63028c2e073ae3a5c1bfaec30694823 ran, optimized the built-in scene kernel by hoisting column geometry and RGB packing outside the pixel loop without changing classification order or arithmetic. 36 exact BMP SHA-256 reference cases across all six phases and six odd/even dimensions pass, including standard 960×540; full 4K test also matches bytes. Linux isolated medians (same process, source predecessor vs new kernel): 960×540 235.743→48.068 ms (5 samples each), 3840×2160 3629.827→534.842 ms (3 samples each). No physical Windows timings claimed. 43 distinct focused local tests passed including startup official asset hash, core, preview, archive and renderer tests; seven platform/display skips. Exact combined candidate workflows pending.

## 2027-01-02 — Granada: shared native transaction integrity

**50% → 50% (5/10).** Latest public stable [v0.2.5](https://github.com/michels-lab/ShiftMe/releases/tag/v0.2.5) exposes Setup (336355608 bytes, SHA-256 metadata `3e0eb1b13b007ea67c64f095478adf67491a60f5810b7396f87180b8e00d471d`); no independent asset-byte download claimed. Main `d5f39873659ea22e7bd106d806630561978837ec` is File Steward report-only after `d16de1c9`; [installed Setup](https://github.com/michels-lab/ShiftMe/actions/runs/53259970149) failed missing first Home heading ink and [Windows CI](https://github.com/michels-lab/ShiftMe/actions/runs/53259970222) failed a preview worker settle test. [#97](https://github.com/michels-lab/ShiftMe/pull/97) exact `2bf09c22edd28452818d54dc495076f77055dbd8` passed four hosted workflows; [Setup](https://github.com/michels-lab/ShiftMe/actions/runs/53262943942) failed. Concurrent WebView2 migration `849c8ed7c35539a328c2e0190c1dd383d1960068` passed [dedicated hosted validation](https://github.com/michels-lab/ShiftMe/actions/runs/53266616260), not a release. Do not modify either concurrent UI branch.

Independent shared engine candidate `granada/shared-desktop-transaction-integrity-20270102`: one-shot scheduler plan identity prevents stale success/failure after pause/resume and A→B→A; primary setter failure rechecks actual desktop identity before permitting retry; generated cache preserves prior/current selected image and stops pruning when readback changes; common path classifier avoids opening UNC/device/drive-relative OS paths in primary/per-monitor readback. Seven new negative regression cases; local focused 59 tests observed (54 passed, 5 platform/display skips), syntax PASS. Not tested on physical Windows here. CI and merge pending, no new release or milestones. Android deferred. Master receipt pending canonical verification; no administrative hold on product.

## 2027-01-02 — Windows Granada: integrated transaction core and native WebView2 scheduler

**50% → 50% (5/10).** [#98](https://github.com/michels-lab/ShiftMe/pull/98) exact 93893893786ddc9305c2543c919df27f265871b3 passed five hosted gates, merged 97932926e8582829f579e3a76be7eb12a40942d8; post-merge six checks PASS, including [installed setup](https://github.com/michels-lab/ShiftMe/actions/runs/53273314821). [#99](https://github.com/michels-lab/ShiftMe/pull/99) exact independently approved head e79f2999070bf00f1df66c34c4a4accdbdcd1f17 combined with #98 at 9060b7776bdead10b5aef2ad0c9fa6414516ae4b; all five exact gates PASS, including [combined Setup](https://github.com/michels-lab/ShiftMe/actions/runs/53273352027); merged bbc8757e445fe9b4f66ff92e792f160a564b0432. Post-merge hosted checks running at this checkpoint, File Steward and native wallpaper PASS. No release created; latest public v0.2.5. #97 installed restore failure remains an objective blocker for its candidate.

[Native WebView2 validation](https://github.com/michels-lab/ShiftMe/actions/runs/53274036126) on db17981180191b4ea90e982c68cf1f084ea56812 passed both jobs: actual scheduler applied and independently verified Windows wallpaper without manual audition, one explicit resume and pause, original bytes unchanged, two verified generations, old restore and save/audition gates still PASS. Four new scheduler regression tests PASS on Linux/Windows (idle RPC, pause cancellation, profile conflict, readonly admission). Searchable collection list and six-phase durations exercised through the host. Separate canonical About viewport candidate 9249029010cb2067c32c9ee9fc1d5cd0b7089099 adds immutable approved assets and actual viewport checks at two sizes; native CI pending. Both remain internal migration host, not a production installer or substitute for existing Tk runtime. #43 historical report superseded, full handoff and archive reference preserved; #52 remains open for unported editor and artwork. Production native events/tray/startup/update/legal/recovery and full editor parity still need exact hosted integration; no Android or owner-device claim. Previous master receipt #338 verified; new receipt prepared for these exact source commits.

## 2027-01-02 — exact convergence follow-up

**50% → 50% (5/10).** #99 merged source bbc8757e445fe9b4f66ff92e792f160a564b0432 all six post-merge workflows PASS, including [installed Setup](https://github.com/michels-lab/ShiftMe/actions/runs/53274442827). [About candidate](https://github.com/michels-lab/ShiftMe/actions/runs/53274555993) exact 9249029010cb2067c32c9ee9fc1d5cd0b7089099 both dedicated jobs PASS. Latest native event candidate d24d9763b14e9a391e8ba6901fdf8baa7ae6d250: [Windows and Linux bridge validation](https://github.com/michels-lab/ShiftMe/actions/runs/53275184882) PASS, actual host captured canonical About at 824/680, restore and save/audition PASS, one native debounce batch from synthetic WinForms power/unlock/display messages caused two automatic applications in total, Windows readback confirmed and paused state plus two backups and unchanged originals verified, WTS notification registration true. No physical events exercised and production host still fixture-only, not an installed release. Final focused local integration 81 tests: 77 passed, four platform skips. No Android or owner acceptance.

## 2027-01-02 — Granada: public Windows upgrade and native convergence

**50% → 50% (5/10).** Release remains [v0.2.5](https://github.com/michels-lab/ShiftMe/releases/tag/v0.2.5). [#113](https://github.com/michels-lab/ShiftMe/pull/113) exact `a6bed275af27577e14ebb00a1ef206f89b3089fd`: [push 53305870604](https://github.com/michels-lab/ShiftMe/actions/runs/53305870604) and [PR 53305873946](https://github.com/michels-lab/ShiftMe/actions/runs/53305873946) both PASS (2/2 jobs each). Actual pinned public v0.2.5 asset installed in isolation; 1,038 payload files, 25 differ from source rebuild. Both upgrade lanes, clean Setup/reinstall/uninstall and exact native payload passed. 100 restore cycles median 57.42 ms / p95 75.92 ms / max 89.31 ms; zero erased frames. Merged into native migration branch at `d60314bbef99aaab669e14c241451a17cc9ecab3`, not main; [post-merge 53308385453](https://github.com/michels-lab/ShiftMe/actions/runs/53308385453) in progress at checkpoint. #110/#111/#112 are ancestors of that merge; redundant PRs closed. [#114](https://github.com/michels-lab/ShiftMe/pull/114) candidate `1da1cbd5ed8f629e49e4fbc2929044ec59cb2f57` implements coalescing nonblocking backups, pre-restore generation verification, native explicit six-file assignment, single undo and draft timelines/presets; 27 focused local tests PASS; [hosted 53308975427](https://github.com/michels-lab/ShiftMe/actions/runs/53308975427) pending. [#115](https://github.com/michels-lab/ShiftMe/pull/115) `363da364bb757142e2b691057eb974325d28c36c` packages verified notices in exact final bundle, verifies installed/reinstalled/upgraded bytes, bilingual native wizard and installer size; 7 focused tests PASS; [hosted 53309470875](https://github.com/michels-lab/ShiftMe/actions/runs/53309470875) pending. No native public release, signer approval, redistribution clearance or physical acceptance. #97 old Tk render and #52 art/remaining parity retain holds. Main Repo sync pending canonical receipt; no milestone increase.
