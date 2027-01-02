"""Opaque dedicated compositor for Home chrome and its native controls."""
import tkinter as tk
from .visual_theme import CARD, BORDER


class HomeSurface(tk.Canvas):
    """A single opaque backing surface owns every native child window item.

    Tk's canvas invalidates the old and new bounds when a window item moves;
    a transparent themed card with separately placed child HWNDs can retain
    stale pixels behind those controls after a native restore.
    """
    def __init__(self,parent):
        super().__init__(parent,width=300,height=150,background=CARD,
                         highlightthickness=1,highlightbackground=BORDER,
                         highlightcolor=BORDER,borderwidth=0,takefocus=False)
        self._items={}
        self._boxes={}

    def allocate(self,widget,box):
        # Canvas coordinates are relative to its drawable inset; the geometry
        # model uses outer client coordinates, so compensate for the border.
        x,y=box.x-1,box.y-1
        # Keep only Tcl pathname keys: a child widget points back to this
        # Canvas through .master. Storing Python widget objects here creates
        # a cycle carrying the Tcl interpreter after root.destroy(), which
        # may then be collected by a background thread.
        key=str(widget)
        item=self._items.get(key)
        if item is None:
            self._items[key]=self.create_window(x,y,anchor="nw",window=widget,
                                                   width=box.width,height=box.height)
        else:
            previous=self._boxes.get(key)
            if previous==box:
                return False
            # Changing a Canvas window item even with identical geometry
            # invalidates its native child. Only submit actual deltas.
            if previous is None or (previous.x,previous.y)!=(box.x,box.y):
                self.coords(item,x,y)
            if previous is None or (previous.width,previous.height)!=(box.width,box.height):
                self.itemconfigure(item,width=box.width,height=box.height)
        self._boxes[key]=box
        return True
