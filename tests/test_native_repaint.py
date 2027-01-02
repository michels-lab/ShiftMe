"""Dashboard lifecycle: no synthetic repaint or preview reconstruction."""
import unittest
from unittest.mock import Mock, patch
from shiftme.__main__ import App
from shiftme.preview_lifecycle import PreviewLifecycle,PreviewKey

class NativeRepaintTests(unittest.TestCase):
    def make_app(self):
        app=App.__new__(App)
        app.window=Mock()
        app.window.state.return_value="normal"
        app.closing=app._exit_pending=app._startup_preparing=False
        app.page="home"
        app.preview=Mock()
        app.preview.winfo_ismapped.return_value=True
        app._preview_lifecycle=PreviewLifecycle()
        app._preview_visibility_after=None
        app._preview_after=None
        app._preview_pending=None
        app._preview_job=Mock()
        app._preview_width=640
        app._preview_height=360
        app.preview_phase=Mock()
        app.preview_phase.get.return_value="Noche"
        app.selected_theme=lambda:"horizon"
        app.selected_display=lambda:"system"
        app.photo=object()
        app.show_preview=Mock()
        app._plan_warmup=Mock()
        return app

    def test_restore_retains_complete_preview_without_render_request(self):
        app=self.make_app()
        lane=app._preview_lifecycle
        lane.rendered=PreviewKey("horizon","night","system",None,640,360)
        with patch("shiftme.__main__.os.name","nt"):
            app._sync_preview_visibility()
            app.window.state.return_value="iconic"
            app._sync_preview_visibility()
            app.window.state.return_value="normal"
            app._sync_preview_visibility()
        self.assertTrue(lane.visible)
        app.show_preview.assert_not_called()
        app._plan_warmup.assert_called()
        app.window.event_generate.assert_not_called()
        app.window.update_idletasks.assert_not_called()
        self.assertIsNotNone(app.photo)

    def test_changed_phase_requires_new_preview_on_restore(self):
        app=self.make_app()
        app._preview_lifecycle.rendered=PreviewKey("horizon","day","system",None,640,360)
        with patch("shiftme.__main__.os.name","nt"):
            app._sync_preview_visibility()
        app.show_preview.assert_called_once_with()

    def test_minimized_geometry_events_do_not_change_preview_size(self):
        app=self.make_app()
        event=Mock(widget=app.preview,width=16,height=16)
        app.window.state.return_value="iconic"
        app.resize_preview(event)
        self.assertEqual((app._preview_width,app._preview_height),(640,360))
        app.window.after.assert_not_called()
