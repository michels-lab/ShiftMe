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
