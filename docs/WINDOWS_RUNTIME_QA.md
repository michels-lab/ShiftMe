# Windows runtime validation

## Hosted gates (historical runtime baseline plus #35/#37–39)

- Native SPI gate: all six scheduled wallpapers and adapted primary fit/fill. Require actual Windows returned source path or exact RGB pixel equality, bounded 5-second cache convergence, restore original wallpaper in finally. Refuse mutation when prior wallpaper cannot be restored.
- Native monitor gate: separate disposable Windows runner for IDesktopWallpaper topology, per-monitor set/readback and restore. The tested runner had one monitor. Synthetic mixed landscape/portrait tests exercise independent dimensions, rollback after partial mutation, topology/readback mismatch, cache aliases and portable settings. This is not physical mixed-monitor acceptance.
- Installed lifecycle: actual approved Setup, real installed launch, registered startup command, tray/background/single-instance, native resume/display-message injection and real wallpaper readback, paused non-mutation, reinstall/uninstall and profile preservation.
- Scheduler: six phase starts, 10-second tick, opt-in changes, bounded retry, current-phase reconciliation after clock jump/gap, no intermediate replay. Native events request prompt GUI-thread reconciliation.
- Actual historical cross-version Setup 0.1.0 to 0.2.0 preserves historical four-image originals and phase boundaries, requires explicit completion to six images, migrates automation paused and preserves owned startup.

## Local diagnostic and preflight

Diagnóstico exports up to 128 meaningful session events, current startup/tray status and monitor geometry/compatibility, only by explicit local save. No names, paths, images, IDs, raw exceptions or network. Pantallas preflights static wallpaper restorability and supported placement without changing wallpaper. Use the export before and after authorized physical login/wake/topology changes; it records resume notifications, not proof of physical suspension. [#37](https://github.com/michels-lab/ShiftMe/pull/37).

## Physical owner acceptance remains separate

Use an isolated test profile or disposable VM first. Back up the actual library to a separate location; never delete originals to test recovery. On authorized owner hardware verify actual login/startup, tray pause/resume, physical sleep/hibernate/wake, monitor connection/disconnection/orientation and independent removable-media recovery. Record Windows version, candidate source and installer SHA-256, affected behavior, before/after and restoration. A green hosted message-injection or synthetic topology test cannot certify physical hardware. No Android or release until applicable Windows gates are satisfied.

Evidence: [native monitor candidate run](https://github.com/michels-lab/ShiftMe/actions/runs/48470630109), [Windows tests](https://github.com/michels-lab/ShiftMe/actions/runs/48470630081), [installed candidate](https://github.com/michels-lab/ShiftMe/actions/runs/48471320450), [cross-version candidate](https://github.com/michels-lab/ShiftMe/actions/runs/48471320893).
