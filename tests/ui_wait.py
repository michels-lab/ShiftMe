from time import monotonic,sleep

def until(window,predicate,timeout=15):
    deadline=monotonic()+timeout
    while not predicate():
        if monotonic()>=deadline:
            raise AssertionError("Tk worker did not settle")
        window.update()
        sleep(.01)

def preview(app):
    app.window.update()
    until(app.window,lambda:(app._preview_lifecycle.visible or app.window.state() in ("iconic","withdrawn") or app.page!="home")
          and not app._preview_job.busy and app._preview_pending is None
          and app._preview_after is None and app._preview_visibility_after is None)

def wallpaper(app):
    until(app.window,lambda:not app._apply_job.busy)

def close(app):
    app.quit()
    if not app.closing:
        until(app.window,lambda:app.closing)
