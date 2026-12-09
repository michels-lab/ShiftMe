"""Generate the Windows executable/Setup icon from the verified Horizon raster."""
from shiftme.product_brand import write_ico

if __name__=="__main__":
    print(write_ico("build/product-brand/ShiftMe.ico"))
