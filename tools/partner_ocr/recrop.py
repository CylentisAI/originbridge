"""Second independent crops of incomplete rows. Work inside SOURCE_DIR.

Never fill a missing identifier from the next or previous line. Locate actual
rules in the scan and record both recognisers, including individual scores.
"""
from gridread import Reader
from scan import Path, os, fitz, groups, deskew, np, cv2, json, re
import argparse
import ctypes
import time

DATA = {
    "ID": (7,489,[0,1,*range(4,15)]),
    "VN1": (1,200,[0,2,3]), "VN2": (1,200,[0,2,3]),
    "VN3": (1,182,[0,2,3]), "U-JO": (15,155,[0,2,3]),
    "KH-min": (18,687,[1,3,4,*range(5,20)]),
}

def crop(g, x1,x2,y1,y2):
    im=g[y1+2:y2-2,x1+3:x2-3]
    if min(im.shape)<8:
        return None
    m=cv2.threshold(im,0,255,cv2.THRESH_BINARY_INV|cv2.THRESH_OTSU)[1]
    for shape in ((1, int(m.shape[1]*.78)),(max(4,int(m.shape[0]*.84)),1)):
        m=cv2.subtract(m,cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones(shape,np.uint8)))
    _,_,stats,_=cv2.connectedComponentsWithStats(m)
    valid=[(x,y,x+w,y+h) for x,y,w,h,a in stats[1:]
           if x>0 and x+w<im.shape[1] and h>=2 and w>=1 and a>=4 and h<50 and w<65]
    if not valid:
        return None
    a,b,c,d=zip(*valid)
    x1,x2,y1,y2=min(a),max(c),min(b),max(d)
    if (y2-y1)<7 or (y2-y1)>44:
        return None
    c=im[y1:y2,x1:x2]
    s=33/c.shape[0]
    c=cv2.resize(c,None,fx=s,fy=s,interpolation=cv2.INTER_CUBIC)
    return cv2.copyMakeBorder(c,6,6,7,7,cv2.BORDER_CONSTANT,value=255)


def horizontal(g,ratio):
    t=cv2.threshold(g,210,255,cv2.THRESH_BINARY_INV)[1]
    core=cv2.morphologyEx(t,cv2.MORPH_OPEN,np.ones((1, max(32,int(g.shape[1]*.018))),np.uint8))
    return groups(np.where((core>0).sum(axis=1)>ratio*g.shape[1])[0],gap=7)


def same(a):
    l,lc,r,rc=a
    return bool(l and lc>=50 and rc>=.88 and l.replace(",",".")==r.replace(",","."))


def read_page(stem, old, g, reader, full):
    cols=DATA[stem][2]
    ident=int(stem=="ID")
    xs=groups(np.asarray(old["xs"]),gap=12)
    if len(xs)!=max(cols)+2:
        return {"skip":True,"xs":xs}
    ys=horizontal(g,.16 if stem=="ID" else .30)
    records=[]; locations=[]; images=[]
    earlier=old.get("rows",[])
    near=3 if stem!="ID" else 4
    seen=set()
    for top,bottom in zip(ys,ys[1:]):
        matched=next((r for r in earlier if abs(r[1]-top)<=near and abs(r[2]-bottom)<=near),None)
        if matched:
            top,bottom=matched[1:3]
        if (top,bottom) in seen or bottom-top<12:
            continue
        seen.add((top,bottom))
        if matched and all(same(v) for v in matched[3+ident:]) and (not full or stem!="KH-min"):
            continue
        code=cols[ident]
        panel=crop(g,xs[code],xs[code+1],top,bottom)
        if panel is None and not matched:
            continue
        if not matched and panel.shape[1]<panel.shape[0]*3.9:
            continue
        row=[matched[0] if matched else 0,top,bottom]+[None]*len(cols)
        for i,idx in enumerate(cols):
            if i+3>=len(matched or []) and stem=="KH-min" and not full and i>=4:
                continue
            if matched and i+3<len(matched) and same(matched[i+3]):
                continue
            img=panel if i==ident else crop(g,xs[idx],xs[idx+1],top,bottom)
            if img is not None:
                locations.append((row,i+3))
                images.append(img)
        records.append(row)
    if images:
        reader.eng.SetVariable("tessedit_char_whitelist","0123456789,.-AEX%MFN*")
        for (row,i),cell in zip(locations,reader.run(images)):
            row[i]=cell
    return {"rows":records, "xs":xs, "n":len(ys), "images":len(images)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("sources",nargs="+",choices=DATA.keys())
    parser.add_argument("--start",type=int,default=0)
    parser.add_argument("--end",type=int,default=10000)
    parser.add_argument("--full",action="store_true")
    parser.add_argument("--out",default="recrops")
    a=parser.parse_args()
    if os.name=="nt":
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
    root=Path(a.out)
    root.mkdir(exist_ok=True)
    r=Reader()
    for stem in a.sources:
        started=time.time()
        total=0
        first,last,_=DATA[stem]
        with fitz.open(stem+".pdf") as pdf:
            for n in range(max(first,a.start),min(last,a.end)+1):
                name=stem+"-"+str(n)+".json"
                f=root/name
                if f.exists():
                    continue
                old=json.loads((Path("cells")/name).read_text(encoding="utf8"))
                g,angle=deskew(pdf[n-1],old["width"])
                if abs(old["angle"]-angle)>.001:
                    raise ValueError("Different image angle")
                data=read_page(stem,old,g,r,a.full)
                data.update(width=old["width"],key=stem,npage=n,full=a.full)
                total+=data.get("images",0)
                f.write_text(json.dumps(data,ensure_ascii=False),encoding="utf8")
                if n%10==0 or n==min(a.end,last):
                    fitz.TOOLS.store_shrink(100)
                    print(stem,n,total,round(time.time()-started,1),flush=True)
if __name__=="__main__":
    main()
