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

    def allocate(self,widget,box):
        # Canvas coordinates are relative to its drawable inset; the geometry
        # model uses outer client coordinates, so compensate for the border.
        x,y=box.x-1,box.y-1
        item=self._items.get(widget)
        if item is None:
            self._items[widget]=self.create_window(x,y,anchor="nw",window=widget,
                                                   width=box.width,height=box.height)
        else:
            self.coords(item,x,y)
            self.itemconfigure(item,width=box.width,height=box.height)
