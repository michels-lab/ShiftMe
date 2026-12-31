"""Window lifecycle contracts independent of the hosted desktop compositor."""
import unittest
from unittest.mock import Mock, patch
from shiftme.__main__ import App


class NativeRepaintTests(unittest.TestCase):
    def make_app(self):
        app=App.__new__(App)
        app.window=Mock()
        app.closing=app._exit_pending=False
        app._repaint_after=None
        return app

    def test_resize_burst_coalesces_and_exit_prevents_scheduling(self):
        app=self.make_app()
        app.window.after.side_effect=["first","second","third"]
        with patch("shiftme.__main__.os.name","nt"):
            for _ in range(3):
                app._schedule_native_repaint()
            app.closing=True
            app._schedule_native_repaint()
        self.assertEqual(app.window.after.call_count,3)
        self.assertEqual([call.args[0] for call in app.window.after_cancel.call_args_list],["first","second"])
        self.assertEqual(app._repaint_after,"third")

    def test_repaint_visible_tree_only_not_hidden_or_other_toplevels(self):
        app=self.make_app()
        root=app.window
        root.state.return_value="normal"
        root.winfo_id.return_value=123
        shown,hidden,dialog=Mock(),Mock(),Mock()
        for widget in (shown,hidden):
            widget.winfo_toplevel.return_value=root
            widget.winfo_children.return_value=[]
        shown.winfo_ismapped.return_value=True
        hidden.winfo_ismapped.return_value=False
        dialog.winfo_toplevel.return_value=dialog
        root.winfo_children.return_value=[shown,hidden,dialog]
        with patch("shiftme.__main__.invalidate_window_tree") as invalidate:
            app._repaint_visible_window()
            invalidate.assert_called_once_with(123)
            root.event_generate.assert_called_once_with("<Expose>",when="tail")
            shown.event_generate.assert_called_once_with("<Expose>",when="tail")
            hidden.event_generate.assert_not_called()
            dialog.event_generate.assert_not_called()
            root.state.return_value="iconic"
            app._repaint_visible_window()
            invalidate.assert_called_once()
