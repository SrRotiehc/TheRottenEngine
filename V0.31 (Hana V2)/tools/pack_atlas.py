"""Build a same-size sprite grid with edge padding. Pillow is only used offline."""
import argparse
import json
import math
from pathlib import Path


def pack(source,destination,margin=1,limit=4096):
    from PIL import Image
    if not 0<=margin<=32 or not 1<=limit<=8192:
        raise ValueError("Invalid atlas dimensions")
    files = sorted(f for f in source.rglob("*") if f.is_file() and
                   f.suffix.lower() in (".png",".jpg",".jpeg",".webp") and f.resolve()!=destination.resolve())
    if not files or destination.suffix.lower()!=".png":
        raise ValueError("Expected images and a PNG target")
    with Image.open(files[0]) as first:
        w,h = first.size
    cw,ch = w+margin*2,h+margin*2
    cols = min(limit//cw,max(1,math.ceil(math.sqrt(len(files)*ch/cw)),math.ceil(len(files)/max(1,limit//ch))))
    if not cols or math.ceil(len(files)/cols)*ch>limit:
        raise ValueError("Atlas too large. Split sprites by scene")
    rows = math.ceil(len(files)/cols)
    sheet = Image.new("RGBA",(cols*cw,rows*ch))
    index = {}
    for n,file in enumerate(files):
        x,y = n%cols*cw,n//cols*ch
        with Image.open(file) as image:
            if image.size!=(w,h):
                raise ValueError(f"Mixed sprite dimensions at {file}")
            sprite = image.convert("RGBA")
        sheet.paste(sprite,(x+margin,y+margin))
        if margin:
            for edge,i in ((0,0),(w-1,margin+w)):
                sheet.paste(sprite.crop((edge,0,edge+1,h)).resize((margin,h)),(x+i,y+margin))
            for edge,i in ((0,0),(h-1,h+margin)):
                sy = y+margin+edge
                sheet.paste(sheet.crop((x,sy,x+cw,sy+1)).resize((cw,margin)),(x,y+i))
        index[file.relative_to(source).as_posix()] = n
    destination.parent.mkdir(parents=True,exist_ok=True)
    sheet.save(destination)
    info = dict(image=destination.name,columns=cols,rows=rows,padding=margin,
                rgbaBytes=sheet.width*sheet.height*4,sprites=index)
    destination.with_suffix(".json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf-8")
    return info


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("destination",type=Path)
    p.add_argument("--margin",type=int,default=1)
    args = p.parse_args()
    print(pack(args.source,args.destination,args.margin))
