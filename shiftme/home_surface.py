"""Ordinary opaque Home container; no embedded Canvas child windows."""
import tkinter as tk
from .visual_theme import CARD, BORDER

class HomeSurface(tk.Frame):
    """Keep standard Tk child placement and paint ownership.

    No canvas window items, synthetic Expose events or parent redraws.
    Retain only pathname/geometry metadata, not Python widgets.
    """
    def __init__(self,parent):
        super().__init__(parent,width=300,height=150,background=CARD,
                         highlightthickness=1,highlightbackground=BORDER,
                         highlightcolor=BORDER,borderwidth=0,takefocus=False)
        self.pack_propagate(False)
        self.grid_propagate(False)
        self._boxes={}

    def allocate(self,widget,box):
        key=str(widget)
        previous=self._boxes.get(key)
        if previous==box:
            return False
        changes={}
        for field,value in (("x",box.x-1),("y",box.y-1),
                            ("width",box.width),("height",box.height)):
            old=None if previous is None else getattr(previous,field)-(1 if field in ("x","y") else 0)
            if value!=old:
                changes[field]=value
        widget.place_configure(**changes)
        self._boxes[key]=box
        return True
