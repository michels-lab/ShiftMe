"""Compare original-read previews with cold streaming and warm thumbnails.

Only synthetic 4K input in an isolated temporary profile. Each measurement
uses a new process; working-set/RSS peaks are not full application RAM.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter,process_time
from PIL import Image,ImageDraw
from shiftme.art import scene,preview_ppm
from shiftme.core import PHASES
from shiftme.library import create_theme,preview_bitmap
from shiftme.thumbnail_cache import preview_source,SMALL_SIDE
from tools.benchmark_preview import peak_mib


def measure(root,ident,mode,iterations):
    walls=[]; cpus=[]
    baseline=peak_mib()
    for _ in range(iterations):
        start=perf_counter(); cpu=process_time()
        if mode=="original":
            raw=preview_bitmap(root,ident,"day")
        else:
            raw=preview_source(root,ident,"day",side=SMALL_SIDE)
        result=preview_ppm(raw,SMALL_SIDE,SMALL_SIDE)
        del raw
        walls.append((perf_counter()-start)*1000)
        cpus.append((process_time()-cpu)*1000)
    peak=peak_mib()
    return {"mode":mode,"samples":iterations,
            "wall_median_ms":round(statistics.median(walls),3),
            "cpu_median_ms":round(statistics.median(cpus),3),
            "baseline_peak_mib":round(baseline,2) if baseline is not None else None,
            "process_peak_mib":round(peak,2) if peak is not None else None,
            "output_bytes":len(result),"output_sha256":sha256(result).hexdigest()}


def run_benchmark():
    with tempfile.TemporaryDirectory(prefix="shiftme-thumbnail-benchmark-") as tmp:
        root=Path(tmp)
        path=root/"4k.bmp"
        with Image.new("RGB",(3840,2160),(12,45,93)) as image:
            draw=ImageDraw.Draw(image)
            for y in range(0,2160,17):
                draw.rectangle((0,y,3839,min(y+16,2159)),fill=(y%256,(y//3)%256,93))
            draw.ellipse((760,180,2400,1800),fill=(226,170,74))
            image.save(path,format="BMP")
        images={phase:scene(phase,64,36) for phase in PHASES}
        images["day"]=path.read_bytes()
        ident=create_theme(root,"Synthetic 4K fixture",images)
        del images
        path.unlink()
        rows=[]
        for mode,n in (("original",3),("cold",1),("warm",5)):
            cmd=[sys.executable,"-m","tools.benchmark_thumbnail_cache",
                 "--case",str(root),ident,mode,str(n)]
            rows.append(json.loads(subprocess.check_output(cmd,text=True)))
        if len({row["output_sha256"] for row in rows})!=1:
            raise RuntimeError("Preview kernels disagree on the synthetic image")
        files=list((root/"generated"/"thumbnails").glob("*.thumb"))
        if len(files)!=1:
            raise RuntimeError("Expected one persistent bounded thumbnail")
        return {"scope":"synthetic 4K preview; not whole application or physical first-paint latency",
                "platform":sys.platform,"source_dimensions":[3840,2160],
                "source_bmp_bytes":(root/"themes"/ident/"day.bmp").stat().st_size,
                "cached_bytes":files[0].stat().st_size,"pixel_parity":True,"cases":rows}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--case",nargs=4,metavar=("ROOT","THEME","MODE","ITERATIONS"))
    args=parser.parse_args()
    if args.case:
        root,ident,mode,n=args.case
        if mode not in ("original","cold","warm") or not 1<=int(n)<=10:
            parser.error("Invalid benchmark case")
        print(json.dumps(measure(Path(root),ident,mode,int(n))))
        return
    result=run_benchmark()
    report=json.dumps(result,indent=2)+"\n"
    if args.output:
        args.output.write_text(report,encoding="utf-8")
    print("THUMBNAIL_BENCHMARK",report,flush=True)


if __name__=="__main__":
    main()
