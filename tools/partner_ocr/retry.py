"""Recover thin or double rules only when all boundaries can be located in the scan."""
from gridread import *
import gridread,ctypes

def guided(g):
    xs,ys=grid(g)
    if len(xs)<2:return xs,ys
    jo=g.shape[1]>2000
    offsets=np.array([0,256,1076,1216,1358] if jo else [0,179,983,1143,1301])
    pred=xs[0]+offsets
    mask=cv2.threshold(g,210,255,cv2.THRESH_BINARY_INV)[1]
    thickness=cv2.morphologyEx(mask,cv2.MORPH_OPEN,np.ones((24,1),np.uint8))
    found=[]
    for x in pred:
        strip=thickness[:,x-19:x+20]
        scores=np.sum(strip>0,axis=0)
        if scores.max()<g.shape[0]*.038:return [],ys
        found.append(int(x-19+np.argmax(scores)))
    return found,ys

def main():
 if os.name=='nt':ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
 reader=Reader();gridread.grid=guided
 for stem,lo,hi in [('VN1',1,200),('VN2',1,200),('VN3',1,182),('U-JO',15,155)]:
    with fitz.open(stem+'.pdf') as doc:
        for n in range(lo,hi+1):
            f=Path(f'cells/{stem}-{n}.json')
            old=json.loads(f.read_text(encoding='utf8'))
            if not old.get('skip'):continue
            w=old["width"]
            g,angle=deskew(doc[n-1],w)
            d=gridread.parsepdf(stem,n,g,reader)
            d.update(angle=angle,width=w,key=stem,npage=n,reading='thin grid')
            print(stem,n,d['xs'],len(d.get('rows',[])),flush=True)
            if d.get('rows'):f.write_text(json.dumps(d,ensure_ascii=False),encoding='utf8')
if __name__=='__main__':main()
