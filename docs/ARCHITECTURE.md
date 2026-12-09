# Architecture
- Deterministic phase selection using local wall-clock time, four ordered starts, night wraps midnight. Timer reconciles after clock changes or resume while process remains running.
- Wallpaper application is explicit opt-in; manual apply is separate. Platform adapter reports errors and deduplicates successful changes.
- Local settings, generated cache and imported themes are separate logical classes. Settings use same-directory staged replace and two previous generations; restoration UI, concurrency and off-device export remain pending.
- Theme identity is immutable UUID for custom collections. Four images per theme now; future manifest should support phase IDs, asset SHA-256, aspect variants and versioned schedules.
- Proposed sync: paired devices, local-first replicated manifest, explicit user opt-in, authenticated encrypted exchange, content-addressed assets, revision/conflict rules, offline queue and revocation. No transport/provider selected; no service subscribed. Android is deferred until Windows gates.
- Original Horizon artwork is procedural and conceptual. Official product identity and master About assets are not yet approved/adopted. No external images or private content.
