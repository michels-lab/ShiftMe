"""Determine Home child bounds from the actual allocated card, never prior size."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Box:
    x:int
    y:int
    width:int
    height:int

    def place(self):
        return dict(x=self.x,y=self.y,width=self.width,height=self.height,bordermode="ignore")


def home_geometry(width,height,heading,phase_title,phase_h,footer,save,apply):
    """All metrics are current Tk requested widths/heights; no saved layout."""
    left,right=14,width-14
    inside=max(1,right-left)
    top=10
    title_h=max(heading[1],phase_title[1])
    footer_h=max(footer[1],save[1],apply[1])
    footer_y=max(top+title_h+20,height-10-footer_h)
    phase_y=max(top+title_h+6,footer_y-11-phase_h)
    well_y=top+title_h+5
    phase_boxes=[]
    for i in range(7):
        a=left+inside*i//7+2
        b=left+inside*(i+1)//7-2
        phase_boxes.append(Box(a,phase_y,max(1,b-a),phase_h))
    apply_w=min(apply[0],inside)
    save_w=min(save[0],max(1,inside-apply_w-8))
    apply_x=right-apply_w
    save_x=apply_x-8-save_w
    return {
        "heading":Box(left,top,min(heading[0],inside),title_h),
        "phase_title":Box(right-min(phase_title[0],inside),top,min(phase_title[0],inside),title_h),
        "preview":Box(left,well_y,inside,max(1,phase_y-8-well_y)),
        "phase_boxes":tuple(phase_boxes),
        "footer":Box(left,footer_y,min(footer[0],max(1,save_x-left-8)),footer_h),
        "save":Box(save_x,footer_y,save_w,footer_h),
        "apply":Box(apply_x,footer_y,apply_w,footer_h),
    }
