"""One allocated image well: image content never negotiates window geometry."""
import tkinter as tk
from .visual_theme import CARD, MUTED


class PreviewSurface(tk.Canvas):
    """Fixed-request drawing surface with independent, centered image content."""
    def __init__(self,parent):
        super().__init__(parent,width=300,height=150,background=CARD,
                         highlightthickness=0,borderwidth=0,takefocus=False)
        self.image=None
        self._positioned=None
        self._photo_item=self.create_image(0,0,anchor="center")
        self._message_item=self.create_text(0,0,fill=MUTED,font=("Segoe UI",10),
                                           anchor="center",justify="center")
        self.bind("<Configure>",self._position,add="+")
    
    def _position(self,event=None):
        width=event.width if event else self.winfo_width()
        height=event.height if event else self.winfo_height()
        if (width,height)==self._positioned:
            return
        self._positioned=(width,height)
        for item in (self._photo_item,self._message_item):
            self.coords(item,width/2,height/2)
        self.itemconfigure(self._message_item,width=max(1,width-16))
    
    def display(self,image):
        self.image=image
        self.itemconfigure(self._photo_item,image=image)
        self.itemconfigure(self._message_item,text="")
        self._position()
    
    def message(self,text):
        self.itemconfigure(self._photo_item,image="")
        self.image=None
        self.itemconfigure(self._message_item,text=text)
        self._position()
    
    def clear(self):
        self.message("")
