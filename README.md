# ShiftMe

Your day. Your atmosphere. — Michel's Lab.

ShiftMe is a Windows-first dynamic wallpaper application. One visual scene evolves through midnight, dawn, morning, noon, afternoon and night. Android and optional device synchronization are planned after Windows acceptance.

## Internal development
Python 3.11+ with Tk and pinned Pillow. Install requirements using `python -m pip install -r requirements.txt`. On Windows, run from the repository root:

    python -m shiftme

Run deterministic tests:

    python -m unittest discover -s tests -v

The default scene is generated locally. Import six JPEG, PNG or BMP images, give the collection a name, and select it from the gallery. Originals are retained byte-for-byte, normalized BMP is used for Windows, and the active theme and schedule can be exported to a new .shiftme file. Portable import disables automatic changes. Missing/corrupt settings recovery requires explicit selection of a valid previous generation. Automatic updates are opt-in; the app must remain running. Preferences and imported images live under LocalAppData/ShiftMe. No account, cloud storage or telemetry is implemented. Update discovery only makes an anonymous public GitHub request after manual action or explicit opt-in for automatic checks.

Windows v0.2.4 is the latest verified official personal-use stable release; subsequent changes are source candidates until exact release gates pass. Six-phase native wallpaper, startup/tray, recovery, approved Horizon identity, bilingual EULA and historical cross-version installed upgrade have been exercised in CI. Physical login/power/mixed monitors/removable media, production signing and complete redistribution review remain pending. Android and synchronization are deferred.

See docs/PROJECT_PROGRESS.md and PROJECT_LOG.md. Source visibility does not grant a license.

Full-library backup (`.shiftmelibrary`) additionally preserves every custom collection, including inactive themes, and the active schedule. Import adds new immutable collections and disables automation; it never replaces an existing theme. Limit: 64 collections and approximately 1 GiB total original image data per snapshot. Use an independent compatible destination; no silent omission of damaged themes. Interrupted promotion may leave complete additional collections, never remove existing ones. Off-device physical acceptance remains pending.

Windows lifecycle: the packaged executable can opt into per-user Windows startup. Bandeja hides only after confirmed registration; double-click opens and right-click offers open/pause/resume/quit. Closing the window exits. A failed tray restores the visible window. Startup never overwrites another registration and profile restoration does not enable startup. Physical login/resume and installer acceptance are separate.

Automatic library generations: after a durable change and on reopening an existing profile, ShiftMe verifies a full local archive and keeps two readable generations when possible. Damaged archives and corrupt primary bytes are retained; interrupted or failed backups do not erase previous generations. Recovery is explicit and disables automation. Same-disk copies are not disaster recovery; keep an independent `.shiftmelibrary` export. Large archives may take time; startup and ongoing archive operations use workers with progress, while the caller waits for verified completion. Retention only prunes validated generated archives, never personal files.

About now includes the immutable approved public author portrait and studio lockup, product/version first, and five labeled canonical contact glyphs. ShiftMe uses the owner-selected Horizon product mark; the owner-approved bilingual EULA v2.0 is registered. The package workflow launches the extracted exact local candidate ZIP, verifies bundle hashes, captures real Home/About at two sizes and validates the manifest with the shared public rendered-evidence gate. Internal QA is not Setup, release or owner visual acceptance.


Automatic scheduler checks the current local phase every 10 seconds. A timer gap >=45 seconds or wall clock jump >=60 seconds relative to monotonic time reconciles the current phase once, only if opted in. No intermediate phase replay. Expected errors retry after 20/40/80/120 seconds, capped at 120; a new target or explicit Apply bypasses old retry state. Paused automation never applies on resume. Synthetic clock tests and actual native message injection have been exercised; neither proves physical sleep or hibernation.


Primary-screen adaptation: Windows (leave existing OS placement unchanged), Ajustar (fit with black letterbox), Rellenar (center crop). ShiftMe renders a bounded primary-screen-ratio bitmap without changing Windows registry placement or original files. Optional Ajustar todas / Rellenar todas uses native IDesktopWallpaper per monitor and preserves the Windows global placement policy. Current settings schema 3 persists the mode through selected/full archive schema 2 (automation disabled on import). Schema 1/2 settings migrate paused. Native display-change and resume notifications request a GUI-thread reconciliation when opted in; clock fallback remains. Hosted message injection is not physical sleep or monitor acceptance.


Windows Setup uses the approved full ShiftMe EULA v2.0 and schema-2 receipt binding the canonical and both localized SHA-256 digests. Do not invent legal terms or copy another product's license. The normal per-user Inno Setup script includes welcome, EULA, optional desktop shortcut, bilingual optional taskbar help, app-presence mutex and safe owned-startup cleanup. It never deletes profile data. The hosted workflow checks approved license before compilation; verifies source and installed bundle, actual installed launch, same-version reinstall, uninstall and synthetic data preservation. A separate workflow rebuilds and upgrades real historical 0.1.0 Setup to 0.2.0 with data preservation. Interactive English and Spanish accepted install/launch/uninstall and selected/unselected desktop shortcut are exercised; production signing and physical owner acceptance remain pending. Hosted signed fixture passes. CI uploads evidence, not a public release binary.


Windows gallery: Nueva opens an editable six-phase preview; each chosen image is validated and snapshotted into a memory-only draft. Cancel writes nothing. Duplicar creates a new immutable collection using the selected original bytes; saving a collection does not activate it or change wallpaper. The gallery reports damaged collections preserved on disk. Selected-theme restore now previews collection name, times and display mode, binds confirmation to exact ZIP digest and decodes every image before import, keeps automation paused and rejects changed settings/archives. Failed preference promotion leaves any complete newly imported collection preserved. No automatic deletion or per-monitor OS placement claimed.

Recover damaged derived bitmaps by explicitly selecting an ID, verifying all six original-image manifest hashes and decoding the originals into a new draft. Saving creates a separate collection; damaged data and current selection remain unchanged. Ctrl+N and Ctrl+D open new/duplicate editors. Compact Home preview adapts to window height to preserve controls. Hosted packaged gate captures actual New and Duplicate editor windows and verifies cancel preserves permanent profile bytes. Actual packaged evidence verified; physical acceptance remains separate.

Library capacity is measured against the existing portable backup limits (64 collections and 1 GiB including manifest allowance). New draft, selected restore, and combined full-library restore reject a resulting over-limit library before new collection promotion; never delete existing data. The gallery displays usage. Full-library confirmation now decodes every original before asking consent; failed confirmed imports pause the live session rather than continue automation from uncertain state. Existing over-limit or damaged collections are preserved; no automatic cleanup or reduction is authorized.


Recovery distinguishes original bytes from regenerable BMPs. Full/selected archives verify original digests and decoding independently of damaged derived files. A missing modern manifest or damaged original still blocks backup publication. Exact repair previews identify damaged/missing BMPs, require regenerated bytes to match historical hashes, preserve damaged bytes under recovery/derived before atomic replacement, retain the collection ID and pause automation if active. Startup offers current-settings repair before older generations; gallery offers repair or a separate copy. Interrupted repairs are retryable; no originals or unknown files are deleted. A different decoder output requires the existing copy workflow.

Windows library responsiveness and independent backups: an unchanged profile with two readable generations verifies original bytes and skips creating a throwaway archive, even at the retention ceiling. Rotation checks its complete deletion plan before pruning and preserves damaged/unknown files. Full-library import preview runs read-only validation on a worker with phase progress and cooperative cancellation; the GUI thread remains responsive during preview. Confirmation still binds to the exact archive digest, and only confirmed import can mutate the profile. Export and confirmed promotion run in archive workers with noncancellable confirmed writes. Windows publishes verified same-directory temporary archives with no-replace rename rather than requiring hard links; Windows tests exercise the path without hard links and collisions. Physical removable-media/off-device acceptance remains pending.

Windows archive operation lifecycle: selected and full portable exports, read-only previews, confirmed imports and post-change automatic generations run off the Tk thread with stage progress. Only read-only previews are cancellable; a confirmed write runs to its real result. Closing during a write waits for the worker, and a tray pause disables current-session automation immediately and defers the durable pause until the archive lock is released. Hidden tray jobs process GUI timers without mapping a modal. Startup recovery and generation verification use workers before the scheduler starts. Selected export checks persisted preferences under the settings lock; both export formats reject existing or dangling destination links. Physical removable-media acceptance remains pending; hosted installed Setup is separately verified.

Windows startup recovery: before a scheduler exists, profile validation, initial backup verification and recovery discovery/promotion use archive workers. Foreground progress is visible; normal background login stays hidden, but damaged profiles require explicit recovery consent. Missing primary settings with nondefault, damaged or missing-collection historical generations never silently launch defaults. Recovery candidates decode originals before consent, exact receipt binds settings and derived repair, and confirmed recovery revalidates a paused profile. Read-only discovery does not create snapshot folders. Modern collections missing integrity manifests cannot downgrade to legacy BMP-only collections. Actual hosted packaged recovery uses a synthetic missing-primary fixture; no owner-device or installed Setup acceptance is implied.


Horizon identity: the checked-in SVG is the selected canonical vector. Its 256-pixel indexed PNG derivative drives dashboard, window, About and tray; the Windows build generates a seven-size ICO for the executable and the gated Setup. No runtime dependence on the private master repository. Android remains deferred.

### Localized Windows license v2.0

Setup requires the complete owner-approved bilingual text, both language files and schema-2 receipt with their SHA-256 hashes. The installer displays the full selected language and installs all three files. The owner explicitly approved the exact v2.0 text on 2026-12-09. Internal Setup QA is authorized; the specific personal-use publication policy below supersedes earlier signature and independent review blockers. Interactive wizard QA is distinct from silent install.


Six-image package contract: 00:00 madrugada, 06:00 amanecer, 09:00 mañana, 12:00 mediodía, 17:00 tarde, 20:00 noche by default, all editable. Existing four-image collections are marked 4/6; duplicate them to supply the two missing originals. The six states correspond to Dawn / Morning / Noon / Afternoon / Night / Late Night. Historical collections are previewable only for their real four phases; wallpaper activation is blocked until completion. Old settings are read paused; preserve their original four boundaries where a six-slot schedule fits, otherwise propose defaults. Historical bytes remain until explicit save. New collections require six independently supplied images; archive readers retain historical four-image originals, never silently manufacture two.

## Installed six-phase migration candidate

Version 0.2.0 is an internal source version, not a published release. The installed lifecycle gate exercises actual registered startup and injects native resume/display messages on an isolated Windows desktop. Interactive accepted installation in both English and Spanish is exercised separately from localized consent/cancel flow; real desktop shortcut choice and Start menu targets are verified. Physical sleep, actual login, mixed-monitor, production signed update and third-party review remain pending; no release is implied.

## Windows update discovery

The fixed header opens the stable Windows update panel. It checks the public release endpoint on request, optionally at startup/resume with six-hour throttling, and reports unavailable rather than current if no stable release is published. The local network-consent file defaults off and is intentionally not transferred by theme/library imports. No credentials or profile data are sent. Release metadata is bounded and origin-checked; SHA-256 and an independently approved trusted Authenticode signer are required for future local installer verification. No signer is approved and no binary is downloaded or executed by the application. A signed local installer preparation/verified restore-point/handoff path is implemented; production feed, approved signer and production signed handoff acceptance remain pending; the disposable hosted signed handoff passed.

## Signed update preparation and restore point

The update panel can prepare a locally downloaded official Setup only when a trusted signer pin and exact stable asset metadata are available. It copies the selected file to a unique staging directory, verifies digest and Authenticode, creates and verifies a user-selected independent library backup, and asks separately before closing ShiftMe and handing off to interactive Setup. Profile and backup are reverified after shutdown, and the executable is protected against write/delete during verification and launch. Cancel never executes the installer. Handoff is not installation success. No signer is approved, so the production action remains disabled; actual disposable signed Setup QA passed, but does not establish production signing or release readiness.

## Per-monitor Windows modes

Ajustar todas / Rellenar todas adapt one phase image independently for each detected monitor, with bounded rendering, readback and rollback. The existing Windows/primary fit/fill modes remain unchanged. Per-monitor mode requires enabled static wallpaper, a restorable previous image on every monitor and compatible Windows global placement (Stretch, Fit or Fill); it never changes global placement or registry policy. The Pantallas action lists real monitor dimensions and positions. In Ajustar todas and Rellenar todas the six phase buttons preview a numbered panel for each detected display. Match the numbers and resolutions to Pantallas. The panels show individual framing at reduced resolution, not relative monitor positions. Previewing does not set the desktop.

If the desktop changes during preparation, a rollback cannot be confirmed, or Windows cannot confirm a write, ShiftMe stops automatic retries. Check your displays and use Reactivar in the tray menu when ready. A warning identifies a session-only pause if the profile could not be saved. Fully restored, transient setter failures still use normal backoff. Mixed physical monitors, sleep and topology changes on owner hardware remain separate acceptance gates.

## Full bilingual interactive Setup validation

Hosted Windows tests exercise both localized license pages and explicit cancellation, followed by accepted interactive installation in English (desktop shortcut left unchecked) and Spanish (selected), real desktop/Start-menu shortcut target verification, optional final-page taskbar help offer and unchanged guide, actual installed executable launch and uninstall/shortcut removal. The taskbar help remains unchecked and never pins automatically. These tests are not a release or physical owner acceptance.

## Multi-image collection editing

The collection editor can select one to six files at once, explicitly assign each to a distinct phase, confirm replacement of occupied draft slots, and validate the entire group off the Tk thread. Invalid files or cancellation leave the draft unchanged. Reorder or remove images before saving; originals and active wallpaper remain untouched. A complete new package still requires six phases.

## Independent backup verification

Verificar respaldo reads and decodes a portable .shiftme or .shiftmelibrary file without importing it, reports its SHA-256 and whether it matches the saved current profile. An older or foreign valid archive remains valid; an unreadable/busy local profile prevents comparison only. Runs on a cancellable worker; never pauses automatic wallpaper or overwrites files. This is a logical readback, not physical USB/disaster-recovery acceptance.

## Local Windows session diagnostics

The Diagnóstico action exports an explicit JSON snapshot of the last 128 meaningful session events, startup/tray state and monitor geometry/compatibility; no network, paths, names, monitor IDs, images or raw exceptions. Pantallas checks whether static wallpaper can be restored and the Windows placement supports per-monitor fit/fill, without mutation. Reports assist physical acceptance but never certify actual login or sleep on their own.

## Version-bound signed update verification

The verifier now uses native WinVerifyTrust and the leaf certificate from its verified provider state, with cached-only revocation checks (fail closed), no PowerShell or network retrieval. Native version resources must agree; only the compiler's observed ASCII-space padding is normalized. The signed installer PE resource must identify ShiftMe and exactly match the stable release version. Hosted QA uses a short-lived self-signed code-signing fixture in the disposable Windows certificate store (noninteractive trust installation, with a bounded CI step), signs a copy of the source-bound Setup and verifies real Authenticode, negative cases, protected launch/install and profile preservation. The unsigned original is unchanged; the certificate and signed copy are removed, and only evidence is uploaded. No production signer is approved or enabled.

## Embedded package provenance

Windows Setup builds now enumerate the exact PyInstaller CArchive and PYZ module names plus base_library.zip, bind them to executable/archive SHA-256, map module roots to CPython/product or installed distribution candidates, and record actual Pillow feature versions. Unclassified and ambiguous candidates stay visible; no legal clearance is inferred. The report joins the native import graph and upstream notices in the installed bundle.

## Exact installed tree validation

Normal Setup manifests bind every bundled file plus the approved bilingual licenses and taskbar guide to exact SHA-256 and byte size. The actual compiler engine banner version and separate launcher PE resource version and selected engine file hashes are recorded for review. Clean install, reinstall and historical upgrade verify the complete installed tree, allowing only explicit Inno-generated lifecycle files, and fail on unexpected stale/extra files. No user files are automatically deleted. Historical receipts without static hashes remain explicitly unbound.

## Six-phase live preview and one-off wallpaper

The dashboard follows the saved schedule's current phase automatically until a phase is selected manually; Ahora resumes following it. The next boundary includes a local-clock minute countdown, including midnight wrap. Aplicar vista explicitly applies the selected collection/phase/display mode while both live and saved automation are paused. It does not activate the collection, save drafts, change the schedule or enable automation. Historical 4/6 collections cannot be applied. The session journal distinguishes selected-preview outcomes from scheduled changes without collecting paths or collection IDs. Exact candidate validation is required before integration.

## Share or add a collection independently

Windows has two independent collection actions. **Agregar colección** opens a six-phase read-only preview of a .shiftme file, then adds its verified originals without activating it, changing the schedule/display mode, or pausing/resuming the existing automation. Re-importing an identical healthy collection (same name and original bytes) reuses it. Damaged or different originals are never silently replaced. **Compartir colección** exports the currently selected complete custom collection with neutral default scheduling, system display mode and automation disabled, without exposing personal settings or changing the active collection. The existing backup/restore actions retain their distinct profile-restoration behavior. Historical four-phase backups can still be restored through their original workflow.


### Batch add without restoring settings

The gallery's Add collection action accepts multiple .shiftme files in one file picker. All six frames of every selected pack are decoded before confirmation; select each pack in the review dropdown. Confirmed import stages the complete batch under the profile lock, revalidates exact receipts and checks combined capacity before promoting new immutable collections. Exact existing or repeated packs are reused. The active collection, draft selection, schedule, automation and settings files are unchanged. A storage error during promotion may preserve complete additions; the UI reports a partial result, refreshes and backs up, and retry reuses the exact additions. It is not a full-library restore.


### Direct Living Worlds ZIP import

The same **Agregar colección** picker accepts individual .shiftme files and flat ZIP lots containing only .shiftme packages, including mixed selections. Each member is reviewed as a genuine six-image collection before one confirmation. The ZIP itself is SHA-256 bound to the reviewed selection; after confirmation, the complete lot and individual package digests are checked again. No files are extracted into the user's library or arbitrary paths: temporary numbered transport snapshots are discarded and the existing staged library-only import owns promotion. Unsafe paths, links, duplicate names, unrelated entries, encrypted packages and excessive sizes/counts are rejected. Existing collections, personal scheduling and active wallpaper are preserved. This is not a general ZIP extractor or a full-library restore.

### Selective collection review

The native Add collection review shows the exact package source (including ZIP member), six original dimensions and derived Windows bitmap dimensions when different. In a batch, browse each pack and choose which ones to include; select all or none, with confirmation disabled for an empty selection. Only the explicitly confirmed positions are imported, with the entire ZIP envelope and chosen original archives revalidated. Existing collections and active wallpaper, preferences and automation remain unchanged. This is independent of the held official artwork catalog.

### Share several collections in one ZIP

Use **Compartir lote ZIP**, select complete custom collections, and choose a new ZIP destination outside the profile. The archive contains individual native .shiftme packs with the exact six original images and neutral settings, not your personal schedule, automation or display preferences. The receiver can use **Agregar colección** and choose which packs to import. An invalid collection or failed readback publishes no partial ZIP; existing destinations are never replaced. This is a collection exchange, not a full profile backup.

Windows update lifecycle: the profile lock is acquired before app presence is advertised. Update consent is held across file selection, verification and final confirmation; pause or quit revokes it and preserves the independent backup. Setup owns a named lifecycle mutex; the normal app refuses startup while Setup runs, with a second check after acquiring app presence and an installer-side check before replacing files. The old installed app exits instead of waiting with its DLLs loaded. Staged installer remains available for manual review; launch is not proof of installed success. Production signing remains disabled.

Windows update preparation offers two explicit choices: **Descargar y preparar actualización** (exact public stable GitHub asset), or **Usar instalador descargado**. Automatic checks never download installers. Both routes use the same staging, SHA-256/size, trusted pinned Authenticode, product/version verification, independent library backup and final interactive consent. Downloads are bounded and cancellable, with HTTPS-only known GitHub asset redirects; partial files are removed. Without an approved production signing pin both choices remain disabled. No live production asset is implied by this feature.

Windows Setup compilation now cross-checks the exact embedded Python payload, native binary inventory, upstream notice bytes and distribution coverage against the bundle manifest. A missing or altered file or inconsistent inventory stops compilation. The build receipt includes a structured unresolved-review list; verified evidence is not redistribution permission.

Official stable update assets use `ShiftMe-Setup-vX.Y.Z.exe`, derived from the same product version recorded in the Setup build receipt. Discovery, explicit HTTP download, local installer preparation and native verification share the exact release origin/name/size/SHA-256 contract; ambiguous or internal unversioned filenames do not enable updates. Internal unsigned Setup output remains separate for historical upgrade QA. The signed hosted fixture exercises the real versioned filename and the public metadata parser without publishing a release or enabling a production signer.


### Windows update connection and installer transaction

The Updates panel distinguishes a newer stable tag without a verifiable Setup, a local version ahead of the published stable release, rate limiting and a timed-out check. A check expires in the UI without enabling stale results; a late network worker is drained before another anonymous request may begin. Metadata and explicit installer download share an origin/status, HTTP framing, bounded chunk and monotonic-deadline contract. Failed or cancelled downloads remove only the new partial installer, never an existing destination or a verified library backup. The native signed installer additionally requires matching numeric PE file and product versions. Production signer remains unapproved and automatic checks remain opt-in.


### Verify a collection ZIP without importing

Verificar respaldo also accepts flat ShiftMe ZIP lots. It validates each native package and all original images through the same bounded transport/decoder as collection import, computes the envelope SHA-256 and compares the six original-byte digests and collection name against the local library independently of active theme or preferences. The result reports complete, partial or unavailable comparison. No imports, activation, or setting writes; damaged derived bitmaps do not invalidate surviving original bytes. Prefixed ZIPs with adjusted central-directory offsets are explicitly rejected.


## Windows personal stable publication — owner decision, 2026-12-17

Michel directly requested publication and removed the commercial signature and independent redistribution-review **publication blockers** for personal-use Windows v0.2.0. This supersedes earlier hold statements for that release only. It is not legal clearance or a commercial distribution authorization. Retain the approved bilingual EULA, upstream third-party notices, exact native evidence, SHA-256, source-bound real Setup install/reinstall/upgrade/uninstall checks and actual installed Home/About captures. Publish the exact tested unsigned Setup only from main, with a stable tag, versioned executable and checksum. Windows may warn about an unknown publisher; automatic or in-app installer execution remains disabled without an approved trusted signer. Independent review, production trust, physical owner review and Android remain separate outstanding work, not pre-publication blockers for this specific personal Windows release. No release is claimed until public assets and tag are read back.

## Living Worlds personal collection library

The selected personal preview library contains 19 six-phase worlds (114 exact original images) under `artwork-source/<world>/personal-preview-2026-12-18`. A source-bound selection manifest binds each preserved revision. These are usable personal collections, not official Full HD artwork; camera continuity and native-resolution production criteria remain pending. The official artwork gate is unchanged.

Windows candidate builds generate a separate native portable payload with `python -m tools.personal_worlds_bundle` and package only those selected archives. `Mundos incluidos` opens the same six-frame selective review and Add collection transaction used for external packages. No import, activation, automatic scheduling, or change to existing settings occurs without the user's explicit selection and confirmation. Exact existing imports are reused. To use a source checkout, build the optional payload first and reopen ShiftMe. The existing v0.2.0 can also import the independently generated flat ZIP lots through **Agregar colección**. Personal packs increase the installed payload and profile storage on import; they are not upscaled or declared official.

### Windows v0.2.1 candidate
All 19 personal collections are installed with ShiftMe, available in the native
collection selector without downloading or manually importing any ZIP. Additional
collections can still be imported separately. The refreshed dark design uses
responsive previews, hover states and the studio's canonical About identity.
Version 0.2.1 is a release candidate until the exact hosted installer and
release checks pass. The earlier Windows v0.2.0 remains published.

### Windows v0.2.2 candidate — explore included worlds
Open **Explorar mundos** (Ctrl+B) beside the collection selector. Filter names, inspect
the six original phase thumbnails and dimensions, and choose a verified world.
Browsing does not write profile data, change the wallpaper, or activate scheduling.
Cancel and stale selection results never activate a world. Choosing a world uses
the existing exact original-byte, deduplicated preparation transaction.
Initial window placement respects the primary usable desktop work area.
v0.2.1 was published and publicly read back on 2026-12-22.


### Dashboard navigation
**Ambiente** (Ctrl+1) is the everyday workspace: choose an included or personal world,
preview any of its six phases, apply the preview independently, or save and apply
the schedule. The schedule displays unsaved or invalid edits without writing them.
**Programación** (Ctrl+2) contains the six editable times and automation controls.
**Biblioteca** (Ctrl+3) groups personal collection creation/extra imports,
sharing, complete or selected backups, verification and maintenance. Switching pages
preserves unsaved settings and does not apply a wallpaper. Ctrl+G returns to the
collection selector. Built-in collections remain bundled with the installer.

### Windows responsiveness and startup (v0.2.4 stable)

The dashboard retains the last verified preview during same-content window restoration or resize; hidden/non-Ambiente surfaces defer visual work while scheduling remains active. The real foreground startup shows verified Michel's Lab and ShiftMe branding with progress from the profile, backup and library workers (no cosmetic duration); background login remains hidden. Windows process DPI awareness is initialized before Tk. Actual mixed-monitor scaling and physical performance remain pending. The official publisher verified v0.2.4.

### Windows startup and thumbnail preparation (v0.2.5 candidate)

Official logos remain byte-for-byte unchanged and appear side by side in the separate startup splash. The dashboard prepares actual geometry and first preview before opaque reveal. Only the selected collection prepares the other phases, one idle worker operation at a time; manual preview, native wallpaper, archives and hidden state take priority. The disposable 640/1350 px cache is separate from originals and backups; cold large BMP previews hash and downsample bounded strips. Full-resolution wallpaper integrity and original persistence remain independent. Exact Windows CI, benchmark, initial observed foreground frame, integration and stable publication are pending.
