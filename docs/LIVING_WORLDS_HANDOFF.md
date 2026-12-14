<!-- Historical handoff: 2026-12-10; live status is PROJECT_LOG.md and PROJECT_PROGRESS.md. -->
# Living Worlds — next chat (2026-12-10)

Owner wants production, not repeated reports, collages or superficial patches. Resume ShiftMe [PR #52](https://github.com/michels-lab/ShiftMe/pull/52) on `feat/windows-visual-personalization`, verify current head before changes. Keep draft pending art. Read `docs/LIVING_WORLDS_ASSET_BACKUP.md` on that branch. No release authorization. Windows first. Overall project 40%, art 0/18 approved packs.

## Approved world identities

1. Deep Forest Fantasy — serenity, mystery; ancient forest/lake/waterfall, stars and fireflies.
2. Cyberpunk Neon Rain — energy, rebellion; futuristic wet avenue, neon and windows.
3. Arctic Aurora — silence, grandeur; snowy mountains/lake, aurora.
4. Mediterranean Dreams — elegance, freedom; coastal villa, lamps.
5. Bioluminescent Cave — curiosity, magic; cavern pool, glowing flora.
6. Beyond Earth — exploration, wonder; alien valley, stars and moons.
7. Gravity Falls — adventure; suspended islands, illuminated temples.
8. Atlantis Reborn — depth; underwater domes, luminous jellyfish.
9. Chronopolis — precision, nostalgia; astronomical clock city, lit mechanisms.
10. The Infinite Library — wisdom; monumental library, lamps and constellations.
11. Crystal Kingdom — clarity; crystal valley, lunar refraction.
12. The Last Colossus — community; giant tree village, lanterns.
13. Obsidian Paradise — strength; volcanic island, glowing lava.
14. Eden X — growth; alien garden, nocturnal flowers.
15. Mayan Future — ingenuity and memory; imagined respectful Maya-inspired future, observatories.
16. Solarpunk Utopia — hope; ecological city, soft architectural lighting.
17. Golden Tomorrow — sophistication; retrofuturist Art Deco metropolis, golden windows.
18. After Humanity — rebirth; reclaimed city, stars and fireflies.

Full cross-app handoff: https://github.com/michels-lab/michel-s-life/issues/270. Owner requires each app to keep its own image binaries.

## Resume production, not another collage

- Prefer one independent master image of Cyberpunk Neon Rain (or complete forest from one master). New chat to avoid repeated image-generator collage context; only ask for a single full-frame scene, then edit the master with a single phase per request. Do not ask for a montage or six-panel output. Five derived edits must preserve scene and camera. Check landmarks and native resolution before acceptance.
- Six phase keys: midnight, dawn, day, noon, dusk, night. Distinct natural light; darkest night reveals coherent details. No text overlays. 16:9, minimum 1920×1080 native, target 3840×2160. Upscaling is not native resolution.
- Save every generated original, even rejected outputs, under artwork-source/world/revision; production only under branding/wallpaper-packs/world, with matching catalog and six real SHA-256 entries. Verify actual GitHub round trip, then test exact head; if transport blocked, explicitly state it. Do not substitute procedural art or commit dummy assets.
- Existing #52 template test expects empty catalog; adapt fixture when real approved assets are present. Do not merge draft just because functional checks pass. No art approved yet.

## Local backup inventory (not remote backup)

10 original PNGs, all 1672×941; existing six forest phase hashes and two forest contact sheet hashes recorded in #52, plus Cyberpunk contact sheets:

- `artwork-source/cyberpunk-neon-rain/rejected-contact-sheets/contact-sheet-01.png` 3,309,335 bytes, SHA-256 `8e085be63ca54064599a106f78b593fe11bcd086da5836326d349b4a1e463554`.
- `artwork-source/cyberpunk-neon-rain/rejected-contact-sheets/contact-sheet-02.png` 3,201,768 bytes, SHA-256 `0e158886944fbb8f0779c9b4d4b80267a38a2f40b63afcdfb576b0f09ab4bc3a`.

Archive name `ShiftMe_Living_Worlds_Handoff_2026-12-10.zip` (31,834,666 bytes; SHA-256 `8f6d50be09192ef289e5173eedb441b85083d9744e29e6e4e05b2692989460f9`). Includes manifest and backup_living_worlds.py. Local ZIP/manifest verified, all 10 original SHA-256 matched. Transfer from authenticated Git environment: extract script, `python backup_living_worlds.py ShiftMe_Living_Worlds_Handoff_2026-12-10.zip --verify-only`, then same command without flag. No force push, no catalog changes; verifies remote originals after fetch. Archive provided in chat, not stored on GitHub; remote binary transport is a blocker. If the new chat cannot access it, owner retains the ZIP.

## Other open technical work

#50 and #51 merged; #51 main 6/6 PASS. Pending isolated strict archive reader `e8b98215db652279c2364d44e6d9e21bd165574d` and bounded pause lock `84724b54e0ebb1a5addff90d00cd3926a6741088`; reconcile, do not duplicate. #43 docs checkpoint needs convergence with current main. Master #229 overlap; central sync not claimed. Physical Windows installed login/power/mixed monitors/removable media, production signing/updater and redistribution still pending, Android deferred. No stable release.


2026-12-14 update: #63 and #64 integrated; #65 native selective review candidate. Original art hold unchanged; see current project progress for exact runs.

2026-12-14 exchange follow-up: #65 integrated, #66 candidate completes selective collection ZIP exchange. Artwork hold remains. Exact evidence in project progress.
