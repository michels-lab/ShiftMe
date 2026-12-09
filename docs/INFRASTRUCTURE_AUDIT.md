# Infrastructure audit
2026-12-09: source repository public, initial main README only. Candidate CI defines Linux source tests and Windows Tk UI smoke with a fake wallpaper adapter. No production secrets, cloud services, telemetry, signing or distribution workflow. Actual Windows wallpaper and installed runtime are unverified. Master registration, managed policy/identity assets, update channel, installer and recovery/concurrent writer controls remain pending. No release authorized.

2026-12-09: Windows Granada candidate adds pinned Pillow 13.0.0 (PyPI), no runtime network or cloud, explicit portable export/import, OS locks. Windows Tk CI still uses fake adapter; actual OS verification is separate. Selected-theme export is not complete library recovery.
