"""Repeatable preview-kernel CPU, wall time and peak-memory measurement.

Run python -m tools.benchmark_preview. Uses disposable generated BMPs only;
does not open Tk, touch user profiles, apply wallpaper or measure first paint.
Each case runs in a separate process, so its peak resident memory is isolated.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from PIL import Image
from shiftme.art import preview_ppm,scene
from shiftme.core import bmp_info


def legacy_ppm(data,max_w,max_h):
    """Historical bounded nearest-neighbor Python kernel for comparison."""
    w,h,offset,stride=bmp_info(data)
    ratio=min(max_w/w,max_h/h,1)
    ow,oh=max(1,int(w*ratio)),max(1,int(h*ratio))
    pixels=bytearray()
    for y in range(oh):
        src_y=h-1-min(h-1,int(y*h/oh))
        for x in range(ow):
            pos=offset+src_y*stride+min(w-1,int(x*w/ow))*3
            pixels.extend(reversed(data[pos:pos+3]))
    return f"P6\n{ow} {oh}\n255\n".encode("ascii")+pixels


def peak_mib():
    if os.name!="nt":
        import resource
        value=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return value/(1024*1024 if sys.platform=="darwin" else 1024)
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[
            (name,ctypes.c_size_t) for name in (
                "PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    psapi=ctypes.WinDLL("psapi",use_last_error=True)
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes=(wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD)
    psapi.GetProcessMemoryInfo.restype=wintypes.BOOL
    row=Counters();row.cb=ctypes.sizeof(row)
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(row),row.cb):
        return None
    return row.PeakWorkingSetSize/(1024*1024)


def measure(path,kernel,width,height,iterations):
    data=Path(path).read_bytes()
    initial_peak=peak_mib()
    fn=legacy_ppm if kernel=="legacy" else preview_ppm
    wall=[];cpu=[]
    for _ in range(iterations):
        start=time.perf_counter(); cpu_start=time.process_time()
        result=fn(data,width,height)
        cpu.append((time.process_time()-cpu_start)*1000)
        wall.append((time.perf_counter()-start)*1000)
    peak=peak_mib()
    return {"source":list(bmp_info(data)[:2]),"kernel":kernel,"well":[width,height],
            "iterations":iterations,"wall_median_ms":round(statistics.median(wall),3),
            "cpu_median_ms":round(statistics.median(cpu),3),"result_bytes":len(result),
            "initial_peak_mib":round(initial_peak,2) if initial_peak is not None else None,
            "process_peak_mib":round(peak,2) if peak is not None else None}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations",type=int,default=8)
    parser.add_argument("--case",nargs=4,metavar=("BMP","KERNEL","WIDTH","HEIGHT"))
    args=parser.parse_args()
    if not 1<=args.iterations<=50:
        parser.error("iterations must be 1–50")
    if args.case:
        path,kernel,w,h=args.case
        if kernel not in ("legacy","native"):parser.error("invalid kernel")
        print(json.dumps(measure(path,kernel,int(w),int(h),args.iterations)))
        return
    with tempfile.TemporaryDirectory(prefix="shiftme-preview-benchmark-") as folder:
        root=Path(folder);small=root/"small.bmp";large=root/"4k.bmp"
        small.write_bytes(scene("night"))
        with Image.new("RGB",(3840,2160),(12,45,93)) as image:
            image.save(large,format="BMP")
        rows=[]
        for source in (small,large):
            for w,h in ((560,350),(1350,660)):
                for kernel in ("legacy","native"):
                    command=[sys.executable,"-m","tools.benchmark_preview","--iterations",str(args.iterations),
                             "--case",str(source),kernel,str(w),str(h)]
                    rows.append(json.loads(subprocess.check_output(command,text=True)))
        print(json.dumps({"scope":"synthetic preview kernel only; no physical desktop UI, GPU or first paint",
                          "platform":sys.platform,"cases":rows},indent=2))


if __name__=="__main__":
    main()
