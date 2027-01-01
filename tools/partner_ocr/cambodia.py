from gridread import *
if os.name=='nt':
 import ctypes
 ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
def extract_page(n,g,r):
 xs,ys=grid(g)
 if len(xs)!=21 or len(ys)<3 or abs((xs[-1]-xs[0])/g.shape[1]-.845)>.03:return {'xs':xs,'n':len(ys),'skip':True}
 imgs=[];final=[]
 for num,(y1,y2) in enumerate(zip(ys[1:],ys[2:])):
    pics=[clip(g,xs[i],xs[i+1],y1,y2,i) for i in (1,3,4,5)]
    if pics[0] is None:continue
    final.append([num+1,y1,y2]);imgs.extend([pic if pic is not None else np.full((30,70),255,np.uint8) for pic in pics])
 if not imgs:return {'xs':xs,'n':len(ys),'skip':True}
 r.eng.SetVariable("tessedit_char_whitelist","0123456789,.-*AEXO")
 items=r.run(imgs)
 return {'xs':xs,'n':len(ys),'rows':[f+items[i*4:i*4+4] for i,f in enumerate(final)]}
def process(start,end,detail=False):
 r=Reader();t0=time.time()
 with fitz.open("KH-min.pdf") as pdf:
    for n in range(start,end+1):
        f=Path(f"cells/KH-min-{n}.json")
        if f.exists() and not detail:continue
        g,a=deskew(pdf[n-1],2670)
        d=extract_page(n,g,r)
        d.update(angle=a,width=2670,key="KH-min",npage=n)
        if detail:print(n,len(d.get("rows",[])),d.get("rows",[])[:4],round(time.time()-t0,1))
        else:f.write_text(json.dumps(d,ensure_ascii=False),encoding="utf8")
        if n%10==0:
            fitz.TOOLS.store_shrink(100)
            print(n,round(time.time()-t0,1),flush=True)
if __name__=='__main__':process(18,687)
