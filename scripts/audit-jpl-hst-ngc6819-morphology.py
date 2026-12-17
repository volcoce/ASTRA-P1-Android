"""Independent frozen-position audit, no astrometric association or WCS fit.
Requires numpy/scipy; only reads training-coordinate artifact, not Gaia CSV.
"""
import argparse, hashlib, io, json, math, re, zipfile
from pathlib import Path
from collections import Counter
import numpy as np
from scipy import ndimage as ndi
from scipy.interpolate import RectBivariateSpline
from scipy.spatial import cKDTree

ROOTS=('ib2o01soq','ib2o02t2q','ib2o03p8q')
HASHES={'source':'adef10a334e5621630cec8ce82a5517ff0413f1561856370bf6ae690d53088db','detectability':'b60a39180faa08e1e5fee445e8986571812be73425e1a43467df19bea604e77a','psf':'6afec1ca316318ed6f25b74defb89fc1bf415b6d19b73242fca3502a97349703'}
PSF_SHA='131e6bd5ef1eef5305761fb27de6789a201825d8fb415175694085bb3351c28a'
def sha(b): return hashlib.sha256(b).hexdigest()
def val(card):
    s=card[10:].strip()
    if s.startswith("'"): return s[1:s.index("'",1)].rstrip()
    s=s.split('/')[0].strip()
    if s in ('T','F'): return s=='T'
    try: return int(s)
    except ValueError:
        try: return float(s.replace('D','E'))
        except ValueError: return s

def hdus(b):
    pos=0
    while pos+2880<=len(b):
        h={}; end=False
        while not end:
            block=b[pos:pos+2880]; pos+=2880
            if len(block)!=2880: raise ValueError('truncated header')
            for i in range(0,2880,80):
                c=block[i:i+80].decode('ascii'); k=c[:8].strip()
                if k=='END': end=True; break
                if c[8:10]=='= ': h[k.upper()]=val(c)
        n=h.get('NAXIS',0); axes=[h[f'NAXIS{i}'] for i in range(1,n+1)]
        count=math.prod(axes) if n else 0; bp=h['BITPIX']; size=(count+h.get('PCOUNT',0))*h.get('GCOUNT',1)*abs(bp)//8
        a=None
        if n and h.get('XTENSION','IMAGE').strip()=='IMAGE':
            a=np.frombuffer(b,dtype={8:'u1',16:'>i2',32:'>i4',64:'>i8',-32:'>f4',-64:'>f8'}[bp],count=count,offset=pos).reshape(tuple(reversed(axes)))
            if h.get('BSCALE',1)!=1 or h.get('BZERO',0)!=0: a=a.astype(float)*h.get('BSCALE',1)+h.get('BZERO',0)
        yield h,a
        pos+=((size+2879)//2880)*2880

def fit(d,e,t,good):
    n=int(good.sum())
    if n<12:return None
    A=np.stack([t[good],np.ones(n)],axis=1)/e[good,None]; b=d[good]/e[good]
    if np.linalg.matrix_rank(A)!=2:return None
    p=np.linalg.lstsq(A,b,rcond=None)[0]; error=np.sqrt(np.linalg.inv(A.T@A)[0,0]); pred=p[0]*t+p[1]
    res=np.where(good,(d-pred)/e,np.nan)
    return dict(flux=float(p[0]),background=float(p[1]),flux_error=float(error),snr=float(p[0]/error),reduced_chi2=float(np.nansum(res**2)/(n-2)),pixels=n),pred,res

class Model:
    def __init__(self,h,data,chip):
        # Photutils STDPSF 2.3.0: detector_id=1 for UVIS2, 2 for UVIS1.
        self.det=3-chip; nx=h['NXPSFS']; ny=h['NYPSFS']; assert (nx,ny,data.shape)==(7,8,(56,101,101))
        self.x=np.array([h[f'IPSFX{i:02d}'] for i in range(1,nx+1)])-1
        self.y=np.array([h[f'JPSFY{i:02d}'] for i in range(1,ny+1)])-1
        self.y=self.y.reshape(2,-1)[self.det-1]-2048*(self.det-1)
        self.raw=data.reshape(2,ny//2,nx,101,101)[self.det-1].astype(float)
        ax=np.arange(101); self.spl=[[RectBivariateSpline(ax,ax,self.raw[j,i].T,kx=3,ky=3,s=0) for i in range(nx)] for j in range(ny//2)]
    def weights(self,x,y):
        i=np.clip(np.searchsorted(self.x,x)-1,0,len(self.x)-2); j=np.clip(np.searchsorted(self.y,y)-1,0,len(self.y)-2)
        a=(np.clip(x,self.x[i],self.x[i+1])-self.x[i])/(self.x[i+1]-self.x[i]); b=(np.clip(y,self.y[j],self.y[j+1])-self.y[j])/(self.y[j+1]-self.y[j]); return i,j,a,b
    def eval(self,x,y,xx,yy):
        i,j,a,b=self.weights(x,y); u=4*(xx-x)+50;v=4*(yy-y)+50
        return sum(w*self.spl[j+dj][i+di](u,v,grid=False) for di,dj,w in [(0,0,(1-a)*(1-b)),(1,0,a*(1-b)),(0,1,(1-a)*b),(1,1,a*b)] if w!=0)
    def independent_grid_sample(self,x,y,xx,yy):
        # Independent direct raw array sampling at integer oversampled nodes;
        # spatial interpolation by sequential linear interpolation (no spline).
        u=np.rint(4*(xx-x)+50).astype(int);v=np.rint(4*(yy-y)+50).astype(int)
        assert np.max(abs(u-(4*(xx-x)+50)))<1e-8 and np.max(abs(v-(4*(yy-y)+50)))<1e-8
        ax=self.x; ay=self.y; x=np.clip(x,ax[0],ax[-1]);y=np.clip(y,ay[0],ay[-1]); out=np.empty(xx.shape)
        for k in np.ndindex(xx.shape):
            a=self.raw[:,:,v[k],u[k]];out[k]=np.interp(y,ay,[np.interp(x,ax,row) for row in a])
        return out

def synthetic(model):
    records=[]
    for X,Y in [(model.x[2],model.y[1]),(1500,1000),(3500,1800)]:
        for fx in (0,.25,.5,.75):
            for fy in (0,.25,.5,.75):
                x,y=X+fx,Y+fy;xx,yy=np.meshgrid(np.arange(round(x)-3,round(x)+4),np.arange(round(y)-3,round(y)+4)); t=model.eval(x,y,xx,yy); exact=model.independent_grid_sample(x,y,xx,yy)
                data=12345*exact+17; e=np.full_like(data,2.);good=np.ones_like(data,dtype=bool); r,_,_=fit(data,e,t,good); wrong,_,_=fit(data,e,model.eval(x+1,y,xx,yy),good)
                # Explicit origin conversion (FITS 1-indexed -> array 0-indexed).
                t1=model.eval((x+1)-1,(y+1)-1,(xx+1)-1,(yy+1)-1)
                records.append((float(np.max(abs(t-exact))),abs(r['flux']-12345),abs(r['background']-17),r['reduced_chi2'],wrong['reduced_chi2'],float(np.max(abs(t-t1)))))
    a=np.asarray(records); return dict(cases=len(a),max_template_error=float(a[:,0].max()),max_flux_error=float(a[:,1].max()),max_background_error=float(a[:,2].max()),max_chi2=float(a[:,3].max()),min_intentional_one_pixel_chi2=float(a[:,4].min()),max_origin_conversion_error=float(a[:,5].max()))

def peaks(im,dq):
    good=np.isfinite(im)&(dq==0); bg=float(np.median(im[good]));sig=max(1e-8,1.4826*float(np.median(abs(im[good]-bg))))
    clean=np.where(good,im-bg,0).astype(np.float32); sm=ndi.gaussian_filter(clean,1.); mask=(sm==ndi.maximum_filter(sm,size=7))&(sm>8*sig)&good; yy,xx=np.where(mask); points=[]
    for k in np.argsort(sm[yy,xx],kind='stable')[::-1][:4000]:
        x,y=int(xx[k]),int(yy[k]);
        if not (5<=x<im.shape[1]-5 and 5<=y<im.shape[0]-5):continue
        sl=np.s_[y-3:y+4,x-3:x+4]
        if not good[sl].all():continue
        a=clean[sl].astype(float);border=np.r_[a[0],a[-1],a[1:-1,0],a[1:-1,-1]];a=np.maximum(a-np.median(border),0)
        if a.sum()<=0:continue
        Y,X=np.indices(a.shape);X=X+x-3;Y=Y+y-3;xc=(a*X).sum()/a.sum();yc=(a*Y).sum()/a.sum();dx,dy=X-xc,Y-yc;cov=np.array([[(a*dx*dx).sum(),(a*dx*dy).sum()],[(a*dx*dy).sum(),(a*dy*dy).sum()]])/a.sum();ev=np.linalg.eigvalsh(cov)
        if ev[0]<.35 or ev[1]>5 or ev[1]/ev[0]>3:continue
        points.append([xc,yc])
    return np.column_stack((xx,yy)),np.asarray(points).reshape(-1,2)

def vec(tree,arr,xy):
    if tree is None:return None
    d,i=tree.query(xy);return [float(v) for v in arr[i]-xy]
def mag(v):return float(np.linalg.norm(v)) if v is not None else None
def enc(a): return [[float(v) if np.isfinite(v) else None for v in r] for r in a]
def quant(a):return [float(x) for x in np.quantile(a,[0,.25,.5,.75,1])] if len(a) else []
def run(folder,out):
    archives={}
    for k,digest in HASHES.items():
        p=folder/f'ngc6819-{k}.zip';assert hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==digest;z=zipfile.ZipFile(p);assert z.testzip() is None;archives[k]=z
    s,d,p=[archives[k] for k in ('source','detectability','psf')]; inv=json.loads(s.read('inventory.json'));assert sha(s.read('selection.json'))==inv['selection_sha256'];
    for r in inv['products']:
        b=s.read('fits/'+r['filename']);assert len(b)==r['bytes'] and sha(b)==r['sha256'];del b
    pb=p.read('STDPSF_WFC3UV_F606W.fits');assert sha(pb)==PSF_SHA; ph,pd=next(hdus(pb));models={k:Model(ph,pd,k) for k in (1,2)}
    report={'source_members_verified':len(inv['products']),'synthetic':{k:synthetic(m) for k,m in models.items()},'chips':[],'registration_performed':False,'wcs_roundtrip':'not independently executed; original nominal pixels reused, no WCS modification'};out.mkdir(exist_ok=True,parents=True)
    for root in ROOTS:
        b=s.read('fits/'+root+'_flc.fits');hh=list(hdus(b)); primary=hh[0][0]; images={(h.get('EXTNAME'),h.get('EXTVER')):(h,a) for h,a in hh if a is not None};
        for ext in (1,2):
            h,im=images['SCI',ext];eh,err=images['ERR',ext];qh,dq=images['DQ',ext];im=im.astype(float);err=err.astype(float);dq=dq.astype(np.uint32);chip=h['CCDCHIP']; assert chip==3-ext and h.get('WCSNAME')=='IDC_2731450pi';assert im.shape==err.shape==dq.shape==(2051,4096); assert all(h.get(k,v)==v for k,v in [('LTM1_1',1),('LTM2_2',1),('LTM1_2',0),('LTM2_1',0),('LTV1',0),('LTV2',0)])
            peak,det=peaks(im,dq); pt=cKDTree(peak) if len(peak) else None;dt=cKDTree(det) if len(det) else None; details=json.loads(d.read(f'{root}-sci{ext}-forced.json'))['quality_propagated']; rows=[]; errdiff=[];distdiff=[]
            for q in details:
                sid=q['source_id']; assert int(sha(sid.encode()),16)%3!=0 and q['quality_admitted'];xy=np.array(q['pixel']);x,y=xy;ix,iy=round(x),round(y);pv=vec(pt,peak,xy);dv=vec(dt,det,xy);row={'source_id':sid,'pixel':q['pixel'],'peak_vector_px':pv,'detection_vector_px':dv,'edge':q['photometry']['edge']}
                for v,key in [(pv,'nearest_image_peak_px'),(dv,'nearest_v1_detection_px')]:
                    if v is not None and q[key] is not None:distdiff.append(abs(mag(v)-q[key]))
                if ix-3<0 or iy-3<0 or ix+3>=im.shape[1] or iy+3>=im.shape[0]:assert row['edge'];rows.append(row);continue
                sl=np.s_[iy-3:iy+4,ix-3:ix+4];a,e,f=im[sl],err[sl],dq[sl];good=np.isfinite(a)&np.isfinite(e)&(e>0)&(f==0); yy,xx=np.mgrid[iy-3:iy+4,ix-3:ix+4];t=models[chip].eval(x,y,xx,yy); result=fit(a,e,t,good);old=q['photometry']['masked'];assert (result is None)==(old is None);row.update(science=enc(a),error=enc(e),dq=f.tolist(),template=enc(t),valid=good.tolist())
                if result:
                    r,pred,res=result;row.update(fit=r,strict=bool(good.all()),predicted=enc(pred),residual_sigma=enc(res));errdiff.append(max(abs(r[k]-old[k])/max(1,abs(old[k])) for k in ('flux','background','flux_error','snr','reduced_chi2')))
                    dip=np.array([np.nansum(res*(xx-x)),np.nansum(res*(yy-y))]);row['residual_dipole']=dip.tolist();row['dipole_cosine_to_detection']=float(dip@dv/(np.linalg.norm(dip)*mag(dv))) if dv is not None and mag(dv)>0 and np.linalg.norm(dip)>0 else None
                    # Core vs outside core, descriptive only; no clipping or fitting.
                    core=((xx-x)**2+(yy-y)**2)<=2.25; row['core_rms_sigma']=float(np.sqrt(np.nanmean(res[core]**2))) if np.isfinite(res[core]).any() else None;row['outer_rms_sigma']=float(np.sqrt(np.nanmean(res[~core]**2))) if np.isfinite(res[~core]).any() else None
                rows.append(row)
            high=[r for r in rows if r.get('strict') and r['fit']['snr']>=8];near=[r for r in high if mag(r['detection_vector_px'])<=3];
            def group(rr):
                return {'n':len(rr),'median_peak_vector':np.median([r['peak_vector_px'] for r in rr],axis=0).tolist() if rr else [],'median_detection_vector':np.median([r['detection_vector_px'] for r in rr],axis=0).tolist() if rr else [],'detection_distance_quantiles':quant([mag(r['detection_vector_px']) for r in rr]),'chi2_quantiles':quant([r['fit']['reduced_chi2'] for r in rr]),'dipole_cosine_quantiles':quant([r['dipole_cosine_to_detection'] for r in rr if r['dipole_cosine_to_detection'] is not None]),'core_rms_quantiles':quant([r['core_rms_sigma'] for r in rr]),'outer_rms_quantiles':quant([r['outer_rms_sigma'] for r in rr])}
            summary={'root':root,'ext':ext,'chip':chip,'n':len(rows),'peak_count':len(peak),'detection_count':len(det),'max_relative_fit_difference':max(errdiff,default=0),'max_distance_difference_px':max(distdiff,default=0),'high':group(high),'near':group(near),'header':{k:h.get(k) for k in ('BUNIT','WCSNAME','CRPIX1','CRPIX2','LTV1','LTV2','LTM1_1','LTM2_2','CCDCHIP','EXTVER')},'err_header':{k:eh.get(k) for k in ('BUNIT','EXTVER','CCDCHIP')},'primary':{k:primary.get(k) for k in ('EXPTIME','FILTER','DETECTOR','INSTRUME','BUNIT','CCDGAIN','PCTECORR','FLATCORR','PHOTCORR','ATODCORR')}}
            report['chips'].append(summary);(out/f'{root}-sci{ext}-residuals.json').write_text(json.dumps(rows,allow_nan=False));print(json.dumps(summary),flush=True);del im,err,dq
        del images,hh,b
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report['synthetic'],indent=2),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('out',type=Path);a=p.parse_args();run(a.folder,a.out)
