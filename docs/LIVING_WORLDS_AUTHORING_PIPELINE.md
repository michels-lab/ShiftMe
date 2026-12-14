# Living Worlds: original-image authoring pipeline

This maintainer workflow is independent of the Windows gallery and does not change user settings, the live wallpaper, or the catalog. It replaces manual hash lists with a reproducible binary capture, remote readback and production preparation flow. It does not generate artwork or authorize its use.

## 1. Preserve every complete revision, including rejected concepts

From a local ShiftMe Git checkout with the repository requirements installed, put the six original JPEG/PNG files in a separate directory, named by phase: midnight, dawn, day, noon, dusk, night. Extensions may be .png, .jpg or .jpeg. Do not resize or overwrite the originals.

    python -m tools.living_worlds capture deep-forest-fantasy concept-01 C:/art/forest --provenance "Record generator, source, date, revision and rights context"

Capture writes only a new artwork-source/<world>/<revision> directory, exact image bytes and a manifest containing SHA-256, original name, native dimensions, bytes and decoded pixel identity. A smaller or visually duplicate concept is still preserved, but is not production-ready. An incomplete/invalid capture leaves no published revision; keep the input directory.

## 2. Commit, push and prove the actual GitHub binary backup

Use an isolated branch; review the exact original paths before committing. Do not add other working changes or unrelated files.

    git switch -c artwork/deep-forest-fantasy-concept-01
    git add -- artwork-source/deep-forest-fantasy/concept-01
    git commit -m "Preserve Deep Forest Fantasy concept-01 originals"
    git push -u origin artwork/deep-forest-fantasy-concept-01
    python -m tools.living_worlds verify deep-forest-fantasy concept-01 --branch artwork/deep-forest-fantasy-concept-01

The verifier requires the canonical ShiftMe GitHub remote, fetches the exact branch, checks its advertised commit, inventory and every Git blob byte against the local revision. Git LFS pointers and a hash-only manifest do not pass. A network or permission failure is a blocked backup, not a success.

## Review a preserved revision locally before approval

    python -m tools.living_worlds review deep-forest-fantasy concept-01 C:/art/review-forest

Open the generated review.html in the new directory. It references the six copied original files without external connections or changes to their bytes. Select each phase, play the cycle, or use the split comparison to inspect whether the same scene, permanent objects, camera and horizon remain fixed. A concept can be reviewed even if its dimensions are below production requirements. Review is not approval or publication.

## 3. Prepare an independently approved production candidate

Only after visual review, confirmed rights/provenance, fixed scene geometry and truly native resolution have been accepted by the owner:

    python -m tools.living_worlds prepare deep-forest-fantasy production-01 C:/art/staged-forest --branch artwork/deep-forest-fantasy-production-01 --name "Deep Forest Fantasy" --description "A forest evolving from midnight through night" --approval "Link or exact reference to actual owner approval"

Prepare verifies the remote original bytes again. Production requires six distinct encoded and decoded pixel identities with matching 16:9 dimensions, minimum 1920×1080, maximum width 4096. The tool cannot infer whether an image was upscaled or whether the scene geometry is identical; inspect provenance and all six frames. It stages exact original bytes, one compatible catalog entry, a source-bound receipt, an offline review.html, and a native .shiftme archive in a new directory. The archive uses the existing product exporter, verifies all six original bytes on readback, and preserves a valid six-phase schedule with automation disabled. It can be loaded through the normal ShiftMe selected-theme import flow without waiting for an app update; explicit import changes the selected collection and leaves automation paused. The authoring command itself never accesses or modifies any user profile. The receipt contains the SHA-256 of the archive. It intentionally does not edit the live catalog or claim a release.

Review the staged pack, merge its catalog entry into the live catalog without overwriting concurrent entries, run the gallery/package/Windows tests and obtain applicable release acceptance. If an approved revision changes, preserve it as another unique revision; never rewrite history. Separate applications maintain their own original-byte backup.

## Scope

The automated tests use synthetic colored fixtures and a disposable bare Git remote, not production artwork. This pipeline does not transfer any existing local archive from ChatGPT or prove a physical/visual acceptance. It requires a real GitHub-accessible checkout for the production commands.


## Official artwork quality and build gate

Owner correction, 2026-12-10: the first Deep Forest Fantasy and Cyberpunk Neon Rain batches were rejected for cartoon-like, artificial rendering. Preserve their originals as rejected concepts when available; never place them in the official catalog. Further image generation requires the owner's instruction. New candidates must use cinematic photorealism, credible materials/reflections, natural lighting and restrained colors; no mere palette filters, illustration-like textures or replacement geometry.

The package builder now requires an explicit reviewed record at artwork-approvals/<world>.json for every official catalog entry. The record must bind the preserved revision and exact catalog entry. Its keys are:

- schema (1), world, revision, decision ("approved" only after actual approval)
- owner_approval_reference (real, independently reviewed approval evidence)
- source_commit (40-character original-backup commit)
- original_manifest_sha256 (SHA-256 of the preserved manifest bytes)
- catalog_entry_sha256 (SHA-256 of canonical tools.living_worlds.json_bytes(entry))
- review, containing exactly six true decisions: photorealistic_cinematic, natural_lighting, fixed_camera_geometry, six_distinct_phases, native_resolution, rights_and_provenance.

Do not create approved records for test art, rejected concepts or unreviewed generated images. An empty official catalog is valid; drafts belong under artwork-source, outside branding. The gate checks actual six original bytes, native file dimensions, decoded pixel uniqueness, catalog metadata and exact packaging inventory. Human reviewers must separately verify the approval reference, whether resolution was native rather than upscaled, scene continuity and artistic quality; the tool does not authenticate an approval or make aesthetic judgments. The source commit is a reference, not a remote readback receipt. Retain the independent remote-byte proof described above.

Run from the checkout:

    python -m tools.living_worlds_catalog_gate
    python -m tools.living_worlds_catalog_gate --bundle dist/ShiftMe

CI runs the source gate before Windows build and compares actual packaged files before executable/Setup acceptance. The historical upgrade baseline remains unchanged. No production artwork is approved by adding this policy or its tests.

## Batch preview delivery from existing ZIP backups

    python -m tools.living_worlds_batch AUDIT.json BACKUP_DIRECTORY NEW_OUTPUT_DIRECTORY

Uses the explicit six-slot phase audit (schema 1) and validates every selected original, including partial worlds, against SHA-256, native dimensions, decoder bounds and global decoded pixel uniqueness. Counts are recomputed and checked; incomplete worlds are reported but never filled or exported. Complete selections are published together to a new directory with separate original PNG/JPEG files, a six-phase offline viewer, native .shiftme archives produced by the actual exporter and a manifest. Import via Add collection, not Restore library, to preserve personal preferences. The workflow is preview-only, independent of official art approval, full-HD production, and remote binary backup. It never writes the catalog or actual profile.

The batch tool also creates verified distribution ZIPs in `lots/`, containing only complete native .shiftme files, grouped by a configurable payload target (default 100 MiB, `--max-lot-mib`). It never splits an individual pack or silently omits a complete selection. Each ZIP member is read back and compared with its exact native archive digest before publication. Extract the ZIPs and use the Windows multi-file Add collections action, not Restore library. The manifest includes lot hashes and covered worlds; the audit hash binds the exact input bytes parsed. No official approval or remote backup is inferred.


### Offline collection gallery and delivery readback

Open the generated top-level `index.html` offline. Every complete world has its original noon frame, an individual six-phase review link and a native package link. Incomplete worlds are explicitly listed with the missing phases and have no package links. The index links all distribution lots.

Batch publication now requires a complete staged readback: original SHA-256 and decoded identity, native archive content and neutral settings, individual HTML viewers, lot member hashes/coverage, index and exact inventory. A failure prevents promotion. Retain the printed MANIFEST_SHA256 independently, then after copying the delivery run:

    python -m tools.living_worlds_batch_verify DELIVERY_DIRECTORY --manifest-sha256 EXPECTED_DIGEST

The verifier is read-only and does not need the source ZIPs or real profile. Without the separately retained digest it establishes internal consistency only; it cannot establish authenticity against a replaced manifest. Incomplete worlds have metadata only and their unavailable output originals are not reverified. The verifier applies to new deliveries containing the top-level index; rerun the batch generator for old deliveries in a fresh directory. A PASS is not an artistic approval, production-quality certification, remote backup or installation result.

### Consolidate independently backed-up partial audits

    python -m tools.living_worlds_audit_merge BACKUP_DIRECTORY NEW_MERGED_DIRECTORY AUDIT_A.json AUDIT_B.json

The command validates each audit against the original ZIPs, fills explicitly missing phases, retains the first reference to identical verified bytes, and rejects conflicting selected phases rather than choosing the latest silently. It revalidates the union (including global decoded-pixel uniqueness and capacity), then publishes a new audit and source-digest receipt together. Input audits and ZIPs are unchanged. Use the merged audit with the existing batch builder; incomplete worlds still cannot become native packages. A successful merge is candidate integrity, not visual approval, native Full HD or remote backup.


### Direct intake from explicitly selected original folders

Organize a staging folder with one directory per named world and only explicitly selected phase originals inside. Use the six canonical stems midnight, dawn, day, noon, dusk, night with PNG/JPG/JPEG extensions. A missing original remains a missing phase; never assign unnamed artwork by guessing. Duplicate names/decoded pixels, extra files and invalid images block the complete transaction.

    python -m tools.living_worlds_source_intake C:/art/selected C:/art/intake-01 --provenance "Generator, date, selected revision and rights context"

This single command preserves every selected original including incomplete worlds in a SHA-named ZIP, creates the existing six-slot audit, builds the offline gallery and native preview packs/lots for complete worlds, and verifies the entire new intake before publication. Inputs remain unchanged. Different intake ZIPs can coexist in a common backup directory for the existing audit-merge command; retain their original filenames. Add the native ZIP lots directly through Windows Add collection. This is a local backup, not GitHub binary verification, official art approval, or production native-resolution certification.

Retain RECEIPT_SHA256 separately. After copying the entire intake, run:

    python -m tools.living_worlds_source_intake C:/art/intake-01 --verify --receipt-sha256 EXPECTED_DIGEST

The verifier checks the selected original ZIP including partial-world bytes, audit, complete native packages, viewers, lot coverage and exact inventory. Without the independent receipt pin it verifies consistency, not authenticity. A failed capture or verification never promotes a partial output.
