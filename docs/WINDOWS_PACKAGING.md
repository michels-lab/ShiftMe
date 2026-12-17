# Windows packaging and launch evidence

## Build and identity

One normal Windows executable, no Developer Edition. Pinned PyInstaller 6.22.3 / Python 3.12 on hosted Windows x64. The extracted candidate bundle is hash-verified and launched in an isolated LocalAppData profile, with actual Home/About captures and canonical Horizon visual gate. Profile continuity, cache removal, derived repair, missing-primary recovery, startup and gallery cancellation have separate actual packaged evidence. No public binary is distributed by these QA workflows.

## Approved Setup

Owner-approved full bilingual EULA v2.0 is bound by schema-2 receipt `packaging/windows/license-approval.json`: canonical SHA-256 b25895f48ec26b4b25517ae6351b30af32f0bcf208ea13638c3be8427a81d30c and separate language hashes. The Inno script uses the selected full language and installs all three texts. Per-user installation, welcome, unchecked optional desktop shortcut, Start menu, unchecked taskbar instructions, app-presence guard and owned-startup cleanup; never deletes profile data.

Hosted exact source QA performs actual compiled Setup, silent install/launch/reinstall/uninstall and independent historical 0.1.0 → 0.2.0 cross-version upgrade. The actual bilingual wizard separately tests decline/accept/cancel before copying, accepted English install with desktop unchecked, Spanish install with desktop selected, shortcut targets, actual installed launch, optional final help offer, uninstall and shortcut removal. No automatic pinning or help launch. [Candidate #33](https://github.com/michels-lab/ShiftMe/pull/33), [actual job](https://github.com/michels-lab/ShiftMe/actions/runs/48471320450/job/148895964029).

## Update integrity and recovery

Public stable metadata is origin/size bounded; automatic network check is opt-in and throttled. Local official Setup preparation requires an independently approved trusted Authenticode SHA-256 pin and exact stable asset hash/size. Unique staging, full independent verified library backup, separate confirmation and post-close profile/backup revalidation precede interactive handoff. No production pin is approved; action stays disabled. Handoff is not installation success. No public release or signed feed exists.

Actual native Authenticode and protected signed Setup handoff passed on disposable Windows with a temporary trusted fixture, including wrong pin/version and tampered/unsigned rejection, independent backup, installation and profile preservation. Production pin remains absent. [Exact main job](https://github.com/michels-lab/ShiftMe/actions/runs/48572200559/job/149242967253).

## Third-party provenance

Actual build notice collector records five upstream notices and 74 native binaries in the observed #33 job; 30 exact source-byte matches, zero unresolved/ambiguous direct/delay PE import names. This is not runtime DLL resolution proof or legal clearance. Static Pillow/wheel dependencies, embedded bootloader code, Microsoft runtime/Inno redistribution, source offers and exact license terms require independent review. Inventory and notices are included in the actual candidate. Do not authorize release from this inventory alone.

The actual merged embedded inventory contains 260 PYZ modules and 155 base-library entries; 305 stdlib, 80 distribution candidates and 30 product. The build manifest binds every installed expected file and four static inputs; actual engine banner 6.7.1 and six compiler inputs are recorded separately from PE launcher version. Candidate verified 1,021 expected files plus two explicit Inno lifecycle files and zero unexpected on installation, reinstall, historical upgrade and signed fixture. [Evidence](https://github.com/michels-lab/ShiftMe/actions/runs/48573101809/job/149246206172). No legal clearance inferred.

## Remaining release gates

Historical hold superseded by the explicit owner decision below for the first personal Windows stable version. Production signing and independent redistribution review remain future obligations, not release blockers for this version. Physical owner review follows publication. Android remains deferred.


## Windows personal stable publication — owner decision, 2026-12-17

Michel directly requested publication and removed the commercial signature and independent redistribution-review **publication blockers** for personal-use Windows v0.2.0. This supersedes earlier hold statements for that release only. It is not legal clearance or a commercial distribution authorization. Retain the approved bilingual EULA, upstream third-party notices, exact native evidence, SHA-256, source-bound real Setup install/reinstall/upgrade/uninstall checks and actual installed Home/About captures. Publish the exact tested unsigned Setup only from main, with a stable tag, versioned executable and checksum. Windows may warn about an unknown publisher; automatic or in-app installer execution remains disabled without an approved trusted signer. Independent review, production trust, physical owner review and Android remain separate outstanding work, not pre-publication blockers for this specific personal Windows release. No release is claimed until public assets and tag are read back.
