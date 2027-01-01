"""Local dual-reader extracts for image-only schedules. Use only independently agreeing cells."""
from pathlib import Path
import sys,os,json,re
for var in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','OMP_THREAD_LIMIT']:
 os.environ[var]='1'
import pymupdf as fitz
import numpy as np
from PIL import Image
import cv2
from collections import Counter
cv2.setNumThreads(1)
def deskew(p,w):
    pix=p.get_pixmap(matrix=fitz.Matrix(w/p.rect.width,w/p.rect.width),colorspace=fitz.csGRAY)
    g=np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width)
    bw=cv2.threshold(g,180,255,cv2.THRESH_BINARY_INV)[1]
    reduced=cv2.resize(bw,(830,round(g.shape[0]*830/w)),interpolation=cv2.INTER_AREA)
    core=cv2.morphologyEx(reduced,cv2.MORPH_OPEN,np.ones((1,24),np.uint8))
    edges=cv2.HoughLinesP((core>35).astype(np.uint8),1,np.pi/1800,98,minLineLength=181,maxLineGap=22)
    if edges is None:return g,0.
    angles=[np.degrees(np.arctan2(y2-y1,x2-x1)) for x1,y1,x2,y2 in edges[:,0] if abs(x1-x2)>170]
    a=float(np.median(angles)) if angles else 0.
    g=cv2.warpAffine(g,cv2.getRotationMatrix2D((w/2,g.shape[0]/2),a,1),g.shape[::-1],borderValue=255)
    return g,a
def groups(vals,gap=5):
    if not len(vals):return []
    return [int(np.median(v)) for v in np.split(vals,np.where(np.diff(vals)>gap)[0]+1)]
def grid(g):
    h,w=g.shape
    bw=cv2.threshold(g,190,255,cv2.THRESH_BINARY_INV)[1]
    def lines(m,ratio):
        r,c=m.shape
        counts=(cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((1,c//29),np.uint8))>0).sum(axis=1)
        return groups(np.where(counts>ratio*c)[0])
    ys=lines(bw,0.34);xs=lines(bw.T,0.15)
    return xs,ys
def sample(k,n,w):
    with fitz.open(k+'.pdf') as pdf:
        g,a=deskew(pdf[n-1],w)
        xs,ys=grid(g)
        print(k,n,w,round(a,3),xs,len(ys),ys[:5],ys[-2:])
        return g,xs,ys
if __name__=='__main__':
 for k,n,w in [('VN1',18,1650),('VN1',142,1650),('VN2',78,1650),('VN3',175,1650),('U-JO',15,2080),('U-JO',84,2080),('U-JO',143,2080),('ID',123,1800),('ID',56,1800)]:sample(k,n,w)
