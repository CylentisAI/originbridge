"""Independent confirmation against the embedded text in PMK 87/2023.
Sample only cells bounded by the same printed row. Never impute a rate.
"""
from gridread import *
import ctypes
DAYS = [2023,2024,2025,2026,2027,2028,2029,2030,2031,2032,2033]
def snippet(g,left,right,top,bottom):
 a=g[top+3:bottom-3,left+4:right-4].copy()
 if min(a.shape)<10:return None
 # Remove tiny grid residue, retaining decimal commas and small punctuation.
 m=cv2.threshold(a,182,255,cv2.THRESH_BINARY_INV)[1]
 m=cv2.subtract(m,cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((1,a.shape[1]//2),np.uint8)))
 n,cc,stats,centers=cv2.connectedComponentsWithStats(m)
 clean=[(x,y,x+w,y+h) for x,y,w,h,size in stats[1:] if size>2 and h>1 and h<31 and w<49]
 if len(clean)<1:return None
 x1,y1,x2,y2=zip(*clean)
 b=a[min(y1):max(y2),min(x1):max(x2)]
 if b.shape[0]<8 or b.shape[0]>25:return None
 b=cv2.resize(b,None,fx=2,fy=2,interpolation=cv2.INTER_LANCZOS4)
 return cv2.copyMakeBorder(b,4,4,7,7,cv2.BORDER_CONSTANT,value=255)
def extract(n,g,r,all_years=False):
 xs,ys=grid(g)
 if len(xs)!=16 or len(ys)<4 or np.max(np.abs(np.array(xs)/g.shape[1]-np.array([204,284,421,893,1364,1473,1582,1694,1807,1919,2032,2144,2256,2368,2481,2593])/2820))>.019:
    return dict(skip=True,xs=xs,n=len(ys))
 indexes=[0,1]+(list(range(4,15)) if all_years else [7,8])
 coords=[];imgs=[]
 for num,(top,bottom) in enumerate(zip(ys[1:],ys[2:])):
    crops=[snippet(g,xs[i],xs[i+1],top,bottom) for i in indexes]
    if any(v is None for v in crops[:2]):continue
    if crops[1].shape[1]<118:continue
    coords.append([num+1,top,bottom])
    imgs.extend([c if c is not None else np.full((30,70),255,np.uint8) for c in crops])
 if not coords:return dict(skip=True,xs=xs,n=len(ys))
 r.eng.SetVariable("tessedit_char_whitelist","0123456789%.,")
 cells=r.run(imgs)
 size=len(indexes)
 return dict(rows=[prefix+cells[i*size:i*size+size] for i,prefix in enumerate(coords)],cols=indexes,xs=xs,n=len(ys))
def runpages(pages,detail=False,w=3900,all_years=False):
 if os.name=="nt":ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
 r=Reader();start=time.time()
 with fitz.open('ID.pdf') as doc:
    for n in pages:
        f=Path(f"cells/ID-{n}.json")
        if f.exists() and not detail:continue
        g,angle=deskew(doc[n-1],w)
        d=extract(n,g,r,all_years=all_years)
        d.update(key="ID",npage=n,angle=angle,width=w)
        if detail:print(n,len(d.get('rows',[])),d.get('rows',[])[:2],round(time.time()-start,1),flush=True)
        else:f.write_text(json.dumps(d,ensure_ascii=False),encoding='utf8')
        if n%10==0:
            fitz.TOOLS.store_shrink(100)
            print(n,round(time.time()-start,1),flush=True)
if __name__=='__main__':runpages(range(7,490), False, 4000, True)
