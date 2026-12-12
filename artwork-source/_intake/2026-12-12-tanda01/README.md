# Living Worlds — raw intake backup

This is not a complete six-phase revision or production art. Both Eden X candidates are unreviewed and below the native full-HD production threshold. Four collages are rejected and must never be included in the official catalog. No approval is inferred.

All seven stored objects were fetched from the exact immutable GitHub commit `1e883c53fe43920ba10685db5a3d2719883ca4d2` as base64 and compared without conversion against the original bytes. Five PNGs are directly stored; one rejected 3,411,433-byte PNG exceeded the connector's observed single-request transport ceiling, so two raw parts are stored in order. The original ZIP remains local; the repository preserves all image bytes and their inventory, not the original ZIP container bytes.

## Read-only validation and reconstruction

From this directory run `python verify_intake.py` to validate every stored file, part and full original SHA-256. Run `python verify_intake.py --restore C:/new-empty-output` to create a new directory of complete originals after validation (never overwrites). The reconstructed collage is rejected, not a production candidate. This method is not the canonical six-phase capture/production approval gate.

## Connector recovery path

Direct sandbox DNS and HTTPS may be unavailable. Encode the exact local original in private Library text chunks, read them through the authorized Files connector, concatenate the base64 without line breaks, and use the authorized GitHub binary blob API. Compare Git blob SHA with the locally computed original, publish a new isolated branch with non-force expected-head update, then fetch every committed file as base64 and compare all bytes against the source. For payloads too large for one connector request, preserve ordered raw parts with per-part and whole-original hashes; validate and reconstruct without changing any bytes. Do not route through public file sharing, change DNS, or expose credentials. Keep partial intake and rejected files outside the official catalog.
