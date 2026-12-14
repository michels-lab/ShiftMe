# Living Worlds — intake recovery and preview bridge

The artwork intake branch stores original PNG bytes and receipts, including rejected collages and split raw blobs. This is separate from the official catalog. Use the bridge to recover all originals and turn an explicit selection into the existing native delivery, without manual re-zipping or inventing phases.

Fetch the artwork branch in an independent worktree. Keep the original intake directory untouched. The selection plan is JSON with schema 1, a batches object mapping each intake directory name to its exact manifest SHA-256, and worlds (each with a world display name and six explicit phase keys: midnight, dawn, day, noon, dusk, night). Each phase is null (missing/unselected) or an object with batch and path referring to an original in that receipt. A candidate can be selected for preview only; rejected collages cannot be selected. Do not choose alternatives automatically. Record the reviewed selection separately.

    python -m tools.living_worlds_intake /path/to/artwork-source/_intake /path/to/plan.json /path/to/new-output

The output contains verified backup ZIPs (all originals, including rejected files), audit.json compatible with the canonical batch/merge tools, delivery/index.html and native packages/lots for complete selections only, and receipt.json. SHA-256, Git blob identity, native image dimensions, original byte counts, safe paths, no duplicate storage, cross-slot decoded uniqueness and actual native package readback are checked. Partial worlds remain incomplete. An exact receipt hash binds the result; retain it separately. The output is a new directory; no mutation of the input or user profile. Import complete packages via Add collection.

The local tool verifies bytes against the supplied manifest, not independently whether the commit is on GitHub. The scoped hosted readback fetches the pinned actual intake commit and tests both real December 12 batches without choosing any alternative. Eight original files are expected, including five rejected collages. No image is approved, no native resolution or geometry claim is inferred, and the official gallery is unchanged.
