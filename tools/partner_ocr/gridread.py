from scan import *
import time
sys.path.insert(0,'ocr')
import tesserocr as tc
import rapidocr_onnxruntime as rapid
from rapidocr_onnxruntime.ch_ppocr_rec import TextRecognizer
from rapidocr_onnxruntime.main import read_yaml,update_model_path,DEFAULT_CFG_PATH
class Reader:
 def __init__(self):
    cfg=update_model_path(read_yaml(DEFAULT_CFG_PATH))["Rec"]
    cfg.update(intra_op_num_threads=1,inter_op_num_threads=1,rec_batch_num=6)
    self.rec=TextRecognizer(cfg)
    self.eng=tc.PyTessBaseAPI(path='.',lang='eng',psm=tc.PSM.SINGLE_LINE)
    self.eng.SetVariable("tessedit_char_whitelist","0123456789,.-*")
    self.eng.SetVariable("classify_enable_learning","0")
 def run(self,imgs):
    results=self.rec([cv2.cvtColor(im,cv2.COLOR_GRAY2BGR) for im in imgs])[0]
    items=[]
    for p,(t,c) in zip(imgs,results):
        im=cv2.resize(p,None,fx=1.7,fy=1.7,interpolation=cv2.INTER_CUBIC)
        im=cv2.threshold(im,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)[1]
        self.eng.SetPageSegMode(tc.PSM.SINGLE_CHAR if im.shape[1] < 1.06*im.shape[0] else tc.PSM.SINGLE_LINE)
        im=cv2.copyMakeBorder(im,10,10,10,10,cv2.BORDER_CONSTANT,value=255)
        self.eng.SetImage(Image.fromarray(im))
        s=self.eng.GetUTF8Text().strip()
        conf=self.eng.MeanTextConf()
        items.append([s,conf,t.strip(),round(float(c),3)])
    return items

def clip(g,x1,x2,y1,y2,ordinal):
 x1+=7;x2-=7;y1+=5;y2-=5
 im=g[y1:y2,x1:x2].copy()
 if im.shape[0]<10:return
 bw=cv2.threshold(im,157,255,cv2.THRESH_BINARY_INV)[1]
 bw=cv2.subtract(bw,cv2.morphologyEx(bw,cv2.MORPH_OPEN,np.ones((1,im.shape[1]//2),np.uint8)))
 n,cc,stats,centroids=cv2.connectedComponentsWithStats(bw)
 valid=[(x,y,x+w,y+h) for x,y,w,h,a in stats[1:] if a>8 and w>1 and h>2 and h<45 and w<52]
 if not valid:return
 a,b,c,d=zip(*valid)
 x1,x2,y1,y2=min(a),max(c),min(b),max(d)
 if y2-y1<12 or y2-y1>41:return
 crop=im[y1:y2,x1:x2]
 return cv2.copyMakeBorder(crop,5,5,6,6,cv2.BORDER_CONSTANT,value=255)
def parsepdf(k,n,g,r):
 xs,ys=grid(g)
 if len(xs)!=5 or len(ys)<3 or abs((xs[-1]-xs[0])/g.shape[1]-(.65 if k=='U-JO' else .79))>0.04:return {'xs':xs,'n':len(ys),'skip':True}
 imgs=[];final=[]
 for num,(y1,y2) in enumerate(zip(ys[1:],ys[2:])):
    pics=[clip(g,xs[i],xs[i+1],y1,y2,i) for i in (0,2,3)]
    if all(x is not None for x in pics):imgs.extend(pics);final.append([num+1,y1,y2])
 if not imgs:return {'xs':xs,'n':len(ys),'skip':True}
 items=r.run(imgs)
 return {'xs':xs,'n':len(ys),'rows':[f+items[i*3:i*3+3] for i,f in enumerate(final)]}
if __name__=='__main__':
 r=Reader()
 for k,n,w in [('VN1',18,1650),('VN1',142,1650),('VN2',78,1650),('VN3',175,1650),('U-JO',15,2080),('U-JO',84,2080),('U-JO',143,2080)]:
    t=time.time()
    g,xs,ys=sample(k,n,w)
    a=parsepdf(k,n,g,r)
    print(round(time.time()-t,2),len(a.get('rows',[])),a.get('rows',[])[:2],flush=True)
