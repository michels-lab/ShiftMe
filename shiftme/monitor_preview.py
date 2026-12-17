"""Read-only preview of each output, numbered as in Pantallas."""
from io import BytesIO
from math import ceil
from PIL import Image,ImageDraw,ImageFont
from .core import bmp_info
from .display import adapt_rgb,bounded_size
from .monitor_wallpaper import ALL_MODES,topology

WIDTH=560


def panels(monitors,height):
    """Keep captions legible at compact window height, even with eight outputs."""
    rows=topology(monitors)
    if type(height) is not int or not 130<=height<=285:
        raise ValueError("Altura de vista previa inválida")
    columns=min(4,len(rows))
    lines=ceil(len(rows)/columns)
    gap=6
    width=(WIDTH-gap*(columns-1))//columns
    high=(height-gap*(lines-1))//lines
    for index,monitor in enumerate(rows):
        line,col=divmod(index,columns)
        count=min(columns,len(rows)-line*columns)
        left=(WIDTH-count*width-(count-1)*gap)//2+col*(width+gap)
        top=line*(high+gap)
        w,h=bounded_size(monitor.size)
        scale=min((width-8)/w,(high-23)/h)
        size=max(1,round(w*scale)),max(1,round(h*scale))
        origin=left+(width-size[0])//2,top+2+(high-23-size[1])//2
        yield index+1,monitor,(left,top,left+width-1,top+high-1),origin,size


def monitor_sheet(data,mode,height,probe,gate):
    if probe is None:
        raise ValueError("No se pueden consultar las pantallas de Windows.")
    gate.check()
    rows=topology(probe())
    layout=list(panels(rows,height))
    gate.check()
    bmp_info(data)
    canvas=Image.new("RGB",(WIDTH,height),"#101721")
    draw=ImageDraw.Draw(canvas)
    font=ImageFont.load_default(size=12)
    with Image.open(BytesIO(data),formats=["BMP"]) as image:
        rgb=image.convert("RGB")
        for number,monitor,box,origin,size in layout:
            gate.check()
            draw.rounded_rectangle(box,radius=5,fill="#202c3b",outline="#435469")
            canvas.paste(adapt_rgb(rgb,size,ALL_MODES[mode]),origin)
            w,h=monitor.size
            label=f"{number}   {w} x {h}"
            center=(box[0]+box[2])//2
            draw.text((center,box[3]-10),label,anchor="mm",font=font,fill="#edf5ff")
    gate.check()
    if topology(probe())!=rows:
        raise ValueError("Las pantallas cambiaron. Vuelve a seleccionar la fase.")
    return f"P6\n{WIDTH} {height}\n255\n".encode("ascii")+canvas.tobytes()
