"""Visual design and schedule controls; never writes preferences."""
import tkinter as tk
from tkinter import ttk
from .core import PHASES,PHASE_LABELS,DEFAULT_TIMES,Schedule,minutes

BG="#101827"
PANEL="#1b2638"
EDGE="#34445e"
FG="#f1f5fa"
MUTED="#a9bad0"
ACCENT="#6ce1cb"
COLORS=dict(zip(PHASES,("#3e4c86","#d98f83","#528fc0","#e4bf72","#ca7b66","#626da4")))
PRESETS={
    "Clásico":DEFAULT_TIMES,
    "Temprano":("00:00","05:00","08:00","11:30","16:30","19:30"),
    "Nocturno":("00:00","07:30","10:30","13:00","18:30","22:00"),
}

def configure_style(window):
    style=ttk.Style(window)
    style.theme_use("clam")
    style.configure("TFrame",background=BG)
    style.configure("TLabel",background=BG,foreground=FG)
    style.configure("TCheckbutton",background=BG,foreground=FG)
    style.configure("TButton",padding=(7,5),font=("Segoe UI",9))
    style.configure("Monitor.TButton",padding=(4,1))
    style.configure("Card.TFrame",background=PANEL)
    style.configure("Card.TLabel",background=PANEL,foreground=FG)
    style.configure("Muted.TLabel",background=BG,foreground=MUTED,font=("Segoe UI",9))
    style.configure("CardMuted.TLabel",background=PANEL,foreground=MUTED,font=("Segoe UI",9))
    style.configure("Accent.TButton",background=ACCENT,foreground=BG,font=("Segoe UI",10,"bold"),padding=(8,5))
    style.map("Accent.TButton",background=[("disabled",EDGE),("active","#9df4e4")],foreground=[("disabled",MUTED)])
    style.configure("Phase.TButton",padding=(2,4),font=("Segoe UI",9))
    style.configure("SelectedPhase.TButton",background=ACCENT,foreground=BG,padding=(2,4),font=("Segoe UI",9,"bold"))
    style.map("SelectedPhase.TButton",background=[("active","#9df4e4")])
    style.configure("Tile.TFrame",background=PANEL)
    style.configure("SelectedTile.TFrame",background=ACCENT)
    style.configure("Tile.TLabel",background=PANEL,foreground=FG)
    style.configure("TileMuted.TLabel",background=PANEL,foreground=MUTED)
    style.configure("Tiny.TButton",padding=(3,2),font=("Segoe UI",9))
    return style

def schedule_segments(schedule):
    """Exact [start,end) minute ranges, including a midnight wrap."""
    points=list(map(minutes,schedule.times))
    result=[]
    if points[0]>0:
        result.append(("night",0,points[0]))
    result.extend((phase,start,end) for phase,start,end in zip(PHASES,points,points[1:]+[1440]))
    return tuple(result)

class Timeline(tk.Canvas):
    def __init__(self,parent,on_phase):
        super().__init__(parent,height=34,bg=BG,highlightthickness=0)
        self.on_phase=on_phase
        self.schedule=Schedule()
        self.point=0
        self.selected=None
        self.valid=True
        self.bind("<Configure>",lambda _:self.draw())
        self.bind("<Button-1>",self.pick)

    def set_state(self,times,point,selected):
        try:
            self.schedule=Schedule(tuple(times))
            self.valid=True
        except ValueError:
            self.valid=False
        self.point=point
        self.selected=selected
        self.draw()

    def pick(self,event):
        if not self.valid or self.winfo_width()<2:
            return
        minute=max(0,min(1439,int(event.x*1440/self.winfo_width())))
        for phase,start,end in schedule_segments(self.schedule):
            if start<=minute<end:
                self.on_phase(phase)
                return

    def draw(self):
        self.delete("all")
        width=max(1,self.winfo_width())
        if not self.valid:
            self.create_text(width/2,16,text="Corrige los seis horarios para ver la línea del día",fill=MUTED,font=("Segoe UI",9))
            return
        for phase,start,end in schedule_segments(self.schedule):
            left,right=width*start/1440,width*end/1440
            self.create_rectangle(left,3,right,21,fill=COLORS[phase],outline=BG)
            if phase==self.selected:
                self.create_rectangle(left+1,3,right-1,21,outline=FG,width=2)
        x=width*self.point/1440
        self.create_line(x,0,x,24,fill=FG,width=2)
        for minute,label,anchor in ((0,"00","w"),(360,"06","center"),(720,"12","center"),(1080,"18","center"),(1440,"24","e")):
            self.create_text(width*minute/1440,29,text=label,anchor=anchor,fill=MUTED,font=("Segoe UI",8))
