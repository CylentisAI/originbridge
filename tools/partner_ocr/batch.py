from gridread import *
import time,os,traceback
if os.name=='nt':
 import ctypes
 ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
def run(jobs,dest):
 root=Path(dest);root.mkdir(exist_ok=True)
 r=Reader()
 start=time.time()
 for k,lo,hi,width in jobs:
    if not Path(k+'.pdf').is_file():continue
    print(k,lo,hi,width,flush=True)
    with fitz.open(k+'.pdf') as doc:
     rows=0
     for n in range(lo,hi+1):
        f=root/f'{k}-{n}.json'
        if f.exists():continue
        try:
            g,angle=deskew(doc[n-1],width)
            d=parsepdf(k,n,g,r)
            rows+=len(d.get('rows',[]))
            d.update(angle=angle,width=width,key=k,npage=n)
            f.write_text(json.dumps(d,ensure_ascii=False),encoding='utf8')
        except Exception as e:
            print(n,type(e),str(e)[:120],flush=True)
            traceback.print_exc()
        if n%10==0:
            fitz.TOOLS.store_shrink(100)
            print(n,rows,round(time.time()-start,1),'s',flush=True)
if __name__=='__main__':run([('VN1',1,200,1650),('U-JO',15,155,2080),('VN2',1,200,1650),('VN3',1,182,1650)],'cells')
