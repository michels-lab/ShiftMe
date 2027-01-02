"""Controlled Windows restore comparison, test-only; never alters real profiles.

Each process starts the actual App with the same isolated profile and phase.
Only one factor changes: Canvas child placement, synthetic paint, or ttk skin.
Reference pixels are captured separately for every variant. A result is
diagnostic evidence, not a release receipt or a physical GPU certification.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

VARIANTS=("ordinary","canvas","forced","flat","legacy")

def child(variant,profile):
    import tkinter as tk
    from shiftme import __main__ as appmod
    from shiftme import visual_theme
    from shiftme.dpi import enable_dpi_awareness,invalidate_window_tree
    enable_dpi_awareness()
    class OldCanvas(tk.Canvas):
        def __init__(self,parent):
            super().__init__(parent,width=300,height=150,background=visual_theme.CARD,
                             highlightthickness=1,highlightbackground=visual_theme.BORDER,
                             borderwidth=0,takefocus=False)
            self._items={}
            self._boxes={}
        def allocate(self,widget,box):
            key=str(widget); previous=self._boxes.get(key)
            if previous==box:return False
            x,y=box.x-1,box.y-1
            if key not in self._items:
                self._items[key]=self.create_window(x,y,anchor="nw",window=widget,
                                                    width=box.width,height=box.height)
            else:
                item=self._items[key]
                if (previous.x,previous.y)!=(box.x,box.y):self.coords(item,x,y)
                if (previous.width,previous.height)!=(box.width,box.height):
                    self.itemconfigure(item,width=box.width,height=box.height)
            self._boxes[key]=box
            return True
    with ExitStack() as stack:
        if variant in ("canvas","legacy"):
            stack.enter_context(patch.object(appmod,"HomeSurface",OldCanvas))
        if variant=="flat":
            stack.enter_context(patch.object(visual_theme,"install_rounded_elements",lambda *_:None))
        window=tk.Tk()
        app=appmod.App(window,profile,adapter=lambda *_:None,start_timer=False,
                       initial_backup="Fixture: no background writes")
        app.select_phase("noon")
        window.geometry("824x700")
        if variant in ("forced","legacy"):
            token=[None]
            def repaint():
                token[0]=None
                if window.state() in ("iconic","withdrawn"):return
                invalidate_window_tree(window.winfo_id())
                queue=[window]
                while queue:
                    widget=queue.pop()
                    if not widget.winfo_ismapped():continue
                    widget.event_generate("<Expose>",when="tail")
                    queue.extend(w for w in widget.winfo_children() if w.winfo_toplevel()==window)
            def mapped(event):
                if event.widget is not window:return
                if token[0] is not None:window.after_cancel(token[0])
                token[0]=window.after(60,repaint)
            window.bind("<Map>",mapped,add="+")
        def ready():
            if app.photo is None or app._preview_job.busy or app._preview_after is not None:
                window.after(40,ready);return
            window.title("ShiftMe — restore probe ready")
        window.after(40,ready)
        window.mainloop()

def image_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def region_error(reference,current):
    from PIL import ImageChops,ImageStat
    if reference.size!=current.size:return 255.
    w,h=reference.size
    errors=[]
    # Exclude window title, live text, focus/hover-sensitive edges and footer.
    for region in ((.025,.065,.235,.14),(.56,.065,.95,.13),
                   (.025,.15,.32,.20),(.05,.35,.94,.72)):
        box=tuple(round(a*b) for a,b in zip(region,(w,h,w,h)))
        diff=ImageChops.difference(reference.crop(box),current.crop(box))
        errors.append(max(ImageStat.Stat(diff).mean))
    return max(errors)

def measure(variant,out,profile):
    import ctypes
    from ctypes import wintypes
    from tools.windows_package_smoke import user,wait_window,activate,position_home,rect,screen_frame
    from tools.workspace_pixels import black_control_region,stable_frame
    user.ShowWindow.argtypes=(wintypes.HWND,ctypes.c_int)
    user.IsIconic.argtypes=(wintypes.HWND,)
    user.IsIconic.restype=wintypes.BOOL
    user.SetCursorPos.argtypes=(ctypes.c_int,ctypes.c_int)
    user.GetForegroundWindow.restype=wintypes.HWND
    user.IsWindow.argtypes=(wintypes.HWND,)
    user.PostMessageW.argtypes=(wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
    with (out/(variant+".log")).open("w",encoding="utf-8") as log:
        process=subprocess.Popen([sys.executable,"-m","tools.restore_ab","--child",variant,str(profile)],
                                 stdout=log,stderr=subprocess.STDOUT)
        try:
            hwnd=wait_window(process,"ShiftMe — restore probe ready",45)
            position_home(hwnd,840,740)
            activate(hwnd)
            user.SetCursorPos(0,0)
            time.sleep(1)
            box=rect(hwnd); reference=screen_frame(box)
            deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                time.sleep(.1)
                frame=screen_frame(box)
                if stable_frame(reference,frame) and not black_control_region(frame):
                    reference=frame;break
                reference=frame
            else:
                raise RuntimeError("Baseline did not settle")
            # A stable black or empty fixture must never become a reference.
            from PIL import ImageStat
            w,h=reference.size
            if max(ImageStat.Stat(reference.crop((round(w*.3),round(h*.4),round(w*.7),round(h*.65)))).stddev)<6:
                raise RuntimeError("Baseline has no rendered preview")
            baseline=out/(variant+"-baseline.png");reference.save(baseline)
            rows=[]
            for cycle,dwell in enumerate((.2,1.,3.),1):
                user.ShowWindow(hwnd,6)
                if not user.IsIconic(hwnd):raise RuntimeError("Minimize failed")
                time.sleep(dwell)
                began=time.perf_counter();user.ShowWindow(hwnd,9)
                deadline=began+5
                first=None;complete=None;black=0;seen=0;first_bad=None;worst=0.
                while time.perf_counter()<deadline:
                    if user.GetForegroundWindow()!=hwnd or user.IsIconic(hwnd) or rect(hwnd)!=box:
                        time.sleep(.02);continue
                    image=screen_frame(box)
                    ms=round((time.perf_counter()-began)*1000,2)
                    if user.GetForegroundWindow()!=hwnd or rect(hwnd)!=box:continue
                    if first is None:first=ms
                    seen+=1
                    defect=black_control_region(image)
                    error=region_error(reference,image)
                    worst=max(worst,error)
                    if defect:black+=1
                    if not defect and error<=5:
                        complete=ms
                        target=out/f"{variant}-{cycle}-complete.png";image.save(target)
                        break
                    if first_bad is None:
                        target=out/f"{variant}-{cycle}-first-incomplete.png";image.save(target)
                        first_bad={"path":target.name,"sha256":image_digest(target),"ms":ms,
                                   "black_region":defect,"mean_region_error":round(error,3)}
                    time.sleep(.02)
                row={"cycle":cycle,"minimized_ms":round(dwell*1000),
                     "first_capture_ms":first,"first_reference_match_ms":complete,
                     "observed_frames":seen,"erased_control_frames":black,
                     "max_region_error":round(worst,3),"first_incomplete":first_bad}
                rows.append(row)
                print("RESTORE_AB",variant,json.dumps(row),flush=True)
            user.PostMessageW(hwnd,0x0010,0,0)
            if process.wait(timeout=20)!=0:raise RuntimeError("Probe process exit failed")
            return {"variant":variant,"baseline_sha256":image_digest(baseline),"cycles":rows}
        finally:
            if process.poll() is None:
                process.kill();process.wait(timeout=10)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child",nargs=2,metavar=("VARIANT","PROFILE"))
    parser.add_argument("--out",type=Path,default=Path("restore-ab-evidence"))
    args=parser.parse_args()
    if os.name!="nt":raise SystemExit("Windows host required")
    if args.child:
        variant,profile=args.child
        if variant not in VARIANTS:parser.error("Invalid variant")
        child(variant,Path(profile));return
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise SystemExit("Dedicated hosted Windows desktop required")
    args.out.mkdir(parents=True,exist_ok=True)
    results=[]
    with tempfile.TemporaryDirectory(prefix="shiftme-restore-ab-") as tmp:
        for variant in VARIANTS:
            profile=Path(tmp)/variant;profile.mkdir()
            try:results.append(measure(variant,args.out,profile))
            except Exception as exc:
                row={"variant":variant,"error":str(exc)}
                results.append(row);print("RESTORE_AB_ERROR",json.dumps(row),flush=True)
    report={"source":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "scope":"actual App source on hosted Windows, isolated fixture, no packaged or physical claim",
            "variants":results}
    (args.out/"restore-ab.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    if any("error" in row or any(c["first_capture_ms"] is None for c in row["cycles"]) for row in results):
        raise RuntimeError("At least one variant lacks comparable evidence")

if __name__=="__main__":
    main()
