import unittest
from unittest.mock import Mock
from shiftme.home_surface import HomeSurface
from shiftme.home_geometry import home_geometry


class HomeGeometryTests(unittest.TestCase):
    def layout(self,w,h):
        return home_geometry(w,h,(153,27),(43,21),29,(191,21),(123,31),(99,31))
    
    def test_maximize_restore_recomputes_all_children_from_current_size(self):
        for w,h in ((636,381),(972,366),(796,381),(636,381),(606,318)):
            with self.subTest(w=w,h=h):
                layout=self.layout(w,h)
                boxes=[v for k,v in layout.items() if k!="phase_boxes"]+list(layout["phase_boxes"])
                for b in boxes:
                    self.assertGreater(b.width,0)
                    self.assertGreater(b.height,0)
                    self.assertGreaterEqual(b.x,0)
                    self.assertGreaterEqual(b.y,0)
                    self.assertLessEqual(b.x+b.width,w)
                    self.assertLessEqual(b.y+b.height,h)
                self.assertEqual(layout["preview"].x+layout["preview"].width,w-14)
                self.assertEqual(layout["apply"].x+layout["apply"].width,w-14)
                self.assertEqual(layout["phase_boxes"][-1].x+layout["phase_boxes"][-1].width,w-16)
                for i,a in enumerate(boxes):
                    for b in boxes[i+1:]:
                        self.assertFalse(max(a.x,b.x)<min(a.x+a.width,b.x+b.width) and max(a.y,b.y)<min(a.y+a.height,b.y+b.height))
        self.assertEqual(self.layout(636,381),self.layout(636,381))

    def test_ordinary_child_placement_updates_only_changed_bounds(self):
        surface=Mock()
        surface._boxes={}
        widget,other=Mock(),Mock()
        compact=self.layout(636,381)
        wide=self.layout(972,366)
        for layout in (compact,wide,compact):
            HomeSurface.allocate(surface,widget,layout["preview"])
            HomeSurface.allocate(surface,other,layout["apply"])
        self.assertEqual(widget.place_configure.call_count,3)
        self.assertEqual(other.place_configure.call_count,3)
        self.assertEqual(widget.place_configure.call_args.kwargs,{"width":compact["preview"].width,"height":compact["preview"].height})
        self.assertEqual(other.place_configure.call_args.kwargs,{"x":compact["apply"].x-1,"y":compact["apply"].y-1})

    def test_geometry_index_does_not_own_tk_child(self):
        import weakref
        class Child:
            def __init__(self,parent):
                self.master=parent
            def __str__(self):
                return ".home.control"
            def place_configure(self,**kw):
                pass
        class Surface:
            def __init__(self):
                self._boxes={}
        surface=Surface()
        widget=Child(surface)
        ref=weakref.ref(widget)
        box=self.layout(636,381)["preview"]
        HomeSurface.allocate(surface,widget,box)
        self.assertEqual(surface._boxes,{".home.control":box})
        del widget
        self.assertIsNone(ref())

    def test_unchanged_layout_does_not_invalidate_native_children(self):
        surface=Mock()
        surface._boxes={}
        widget=Mock()
        box=self.layout(636,381)["preview"]
        self.assertTrue(HomeSurface.allocate(surface,widget,box))
        for _ in range(20):
            self.assertFalse(HomeSurface.allocate(surface,widget,box))
        widget.place_configure.assert_called_once()
