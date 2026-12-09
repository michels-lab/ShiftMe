# ShiftMe

Your day. Your atmosphere. — Michel's Lab.

ShiftMe is a Windows-first dynamic wallpaper application. One visual scene evolves through dawn, day, dusk and night. Android and optional device synchronization are planned after Windows acceptance.

## Internal development
Python 3.11+ with Tk and the standard library. On Windows, run from the repository root:

    python -m shiftme

Run deterministic tests:

    python -m unittest discover -s tests -v

The default scene is generated locally. Import a set of four uncompressed 24-bit BMP files for a custom theme. Automatic updates are opt-in; the app must remain running. Preferences and imported images live under LocalAppData/ShiftMe. No network, account, cloud storage or telemetry is implemented.

This is source development, not a stable release or installer. Windows runtime, recovery, startup, approved visual identity, packaging, Android and synchronization remain pending.

See docs/PROJECT_PROGRESS.md and PROJECT_LOG.md. Source visibility does not grant a license.
