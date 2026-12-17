"""WFC3/UVIS pixel-to-telescope calibration diagnostic, without sky WCS.

Exact archived CRDS file names and SIAF 1.90 bytes. Explicitly separate
science IDCTAB and operational SIAF coordinate systems. This is not an
attitude solution; no FGS/planet fit or total covariance is produced.
"""
import hashlib
import io
import json
import pathlib
import re
import sys
import urllib.request
import zipfile

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS

PILOT_SHA = "f8bd4451b8d7baa72cd4acc08832c34ade0f974be8789064d35324380acc31a5"
SIAF_URL = "https://raw.githubusercontent.com/spacetelescope/pysiaf/main/pysiaf/prd_data/HST/siaf.dat-1.90"
SIAF_GIT_BLOB = "9a8bcfb8512d9f37cc60869cf6206cda03fb6264"
CRDS = "https://hst-crds.stsci.edu/unchecked_get/references/hst/"
PILOT_REFERENCE_SHA = {
    "2731450pi_idc.fits":"217fbdb90937a5d4735698ef7ecbceb2f8f1726d6513ac4e02960431994d82ac",
    "y7b1516hi_d2i.fits":"9e000fbb75f8befe4d5b91dde2095bf8cfc51183006b5edcf02449e1e6e21955",
    "1cl1823ki_npl.fits":"693be76cd90765cfae89ec1bd7cc7f9941b0c3259789861c0fa0b21681c6f71e"
}
ARCSEC = 206264.80624709636
ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests/fixtures/jpl-hst-fixed-control-v1.json"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def fetch(url, path, max_bytes=200_000_000):
    if path.exists():
        return path.read_bytes()
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent":"ASTRA-research/1.0"}),timeout=120) as r:
        raw = r.read(max_bytes+1)
    if len(raw)>max_bytes or not raw:
        raise ValueError("invalid calibration download size")
    path.write_bytes(raw)
    return raw


def norm(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def body_vector(v2v3):
    a,d = np.asarray(v2v3,dtype=float).T / ARCSEC
    return np.column_stack((np.cos(a)*np.cos(d),np.sin(a)*np.cos(d),np.sin(d)))


def angles(v):
    return ARCSEC*np.column_stack((np.arctan2(v[:,1],v[:,0]),np.arctan2(v[:,2],np.hypot(v[:,0],v[:,1]))))


def orient(ideal, ref, theta, parity):
    """HST SICS to V2/V3: parity on X, angle measured from V3."""
    t=np.deg2rad(theta);c,s=np.cos(t),np.sin(t)
    transform=np.array([[parity*c,s],[-parity*s,c]])
    offset=np.asarray(ideal)@transform.T
    planar=np.asarray(ref)+offset
    a,d=np.asarray(ref)/ARCSEC
    origin=body_vector(np.array([ref]))[0]
    east=np.array([-np.sin(a),np.cos(a),0.])
    north=np.array([-np.cos(a)*np.sin(d),-np.sin(a)*np.sin(d),np.cos(d)])
    vectors=norm(origin+offset[:,0,None]*east/ARCSEC+offset[:,1,None]*north/ARCSEC)
    return planar,angles(vectors),vectors


def polynomial(p, coeff, order):
    x,y=np.asarray(p,dtype=float).T
    # IDCTAB Cij: total degree i, x exponent j, y exponent i-j.
    terms=np.column_stack([x**j*y**(i-j) for i in range(order+1) for j in range(i+1)])
    return terms@coeff


def read_siaf(raw):
    # HST fixed-format CAJ/CAK records as in PySIAF read_hst_siaf.
    lines=raw.decode("ascii").splitlines();result={}
    for chip in (1,2):
        name=f"IUVIS{chip}"
        matches=[i for i,l in enumerate(lines) if l[:10].strip()==name and l.rstrip().endswith("CAJ")]
        if len(matches)!=1:raise ValueError(f"SIAF aperture not unique: {name}")
        i=matches[0];a,b,c=lines[i:i+3]
        if not all(l.rstrip().endswith("CAJ") for l in (a,b,c)):raise ValueError("bad CAJ records")
        order=int(c[2]);parity=int(c[:2]);n=(order+1)*(order+2)//2
        poly=[]
        for l in lines[i+3:]:
            tag=l.rstrip()
            if tag.endswith("CAK") or tag.endswith("AK"):
                poly.append([float(l[:15]),float(l[15:30])])
                if tag.endswith("AK") and not tag.endswith("CAK"):break
            elif l[:10].strip().startswith("IUVIS") and tag.endswith("CAJ"):break
        if len(poly)!=n or parity not in (-1,1):raise ValueError("bad SIAF coefficients")
        result[chip]={"name":name,"ref":[float(a[10:25]),float(a[25:40])],
             "theta":float(b[45:60]),"parity":parity,"xyref":[float(c[3:18]),float(c[18:33])],
             "order":order,"coeff":np.asarray(poly)}
    return result


def read_idc(path,chip,filt,siaf):
    with fits.open(path,memmap=False,checksum=True) as h:
        h.verify("exception")
        if h[0].header["INSTRUME"]!="WFC3" or h[0].header["DETECTOR"]!="UVIS":raise ValueError("wrong IDC detector")
        order=int(h[0].header["NORDER"])
        if not 1<=order<=9:raise ValueError("unsupported IDC polynomial degree")
        parity=h[0].header.get("PARITY")
        parity_source="IDCTAB"
        if parity is None:
            parity=siaf["parity"];parity_source="SIAF_DIAGNOSTIC_FALLBACK"
        parity=int(parity)
        if parity not in (-1,1):raise ValueError("invalid IDC parity")
        table=h[1].data
        rows=[(i,r) for i,r in enumerate(table) if int(r["DETCHIP"])==chip and str(r["FILTER"]).strip().upper()==filt and str(r["DIRECTION"]).strip().lower() in ("forward","1")]
        if len(rows)!=1:raise ValueError("no unique exact chip/filter forward IDC row")
        index,r=rows[0]
        coeff=np.asarray([[0.,0.]]+[[float(r[f"CX{i}{j}"]),float(r[f"CY{i}{j}"])] for i in range(1,order+1) for j in range(i+1)])
        scale=float(r["SCALE"])
        # STWCS explicitly normalizes legacy unit-linear coefficient models.
        normalized=bool(coeff[2,0]==1. and scale!=1.)
        if normalized:coeff*=scale
        values={"order":order,"row_index":index,"chip":chip,"filter":filt,"scale":scale,
                "ref":[float(r["V2REF"]),float(r["V3REF"])],"theta":float(r["THETA"]),
                "xyref":[float(r["XREF"]),float(r["YREF"])],"shape":[int(r["XSIZE"]),int(r["YSIZE"])],
                "parity":parity,"parity_source":parity_source,"legacy_scale_normalized":normalized,"coeff":coeff}
        if not np.isfinite(coeff).all() or not np.isfinite([scale,*values["ref"],values["theta"],*values["xyref"]]).all() or scale<=0:raise ValueError("invalid calibration coefficients")
        return values


def image_to_detector(p,header):
    # Input p is zero-based centroid, FITS physical coordinates one-based.
    m=np.array([[float(header.get("LTM1_1",1)),float(header.get("LTM1_2",0))],
                [float(header.get("LTM2_1",0)),float(header.get("LTM2_2",1))]])
    offset=np.array([float(header.get("LTV1",0)),float(header.get("LTV2",0))])
    if not np.allclose(m,np.eye(2),atol=0,rtol=0):raise ValueError("binned/rotated detector mapping not yet supported")
    return np.asarray(p)+1-offset


def interpolate(data,xy,crpix,crval,cdelt):
    q=(np.asarray(xy)-crval)/cdelt+crpix-1.
    x,y=q.T
    # Never silently clamp the requested reference grid.
    if not np.isfinite(q).all() or np.any(x<0) or np.any(y<0) or np.any(x>data.shape[1]-1) or np.any(y>data.shape[0]-1):
        raise ValueError("outside distortion lookup grid")
    x0=np.floor(x).astype(int);y0=np.floor(y).astype(int)
    x1=np.minimum(x0+1,data.shape[1]-1);y1=np.minimum(y0+1,data.shape[0]-1)
    a=x-x0;b=y-y0
    return (1-a)*(1-b)*data[y0,x0]+a*(1-b)*data[y0,x1]+(1-a)*b*data[y1,x0]+a*b*data[y1,x1]


def lookup(path,chip,xy,allow_missing_axis=False):
    result=[];used=[]
    with fits.open(path,memmap=False,checksum=True) as h:
        h.verify("exception")
        for axis in ("DX","DY"):
            found=[(i,x) for i,x in enumerate(h) if x.name==axis and int(x.header.get("CCDCHIP",-1))==chip]
            if not found and allow_missing_axis:
                result.append(np.zeros(len(xy)));used.append(None);continue
            if len(found)!=1:raise ValueError(f"missing/ambiguous {axis} lookup for chip {chip}")
            i,x=found[0];data=np.asarray(x.data,dtype=float)
            if data.ndim!=2 or not np.isfinite(data).all():raise ValueError("bad lookup data")
            # STWCS DET2IMCorr.createD2ImHdr and NPOLCorr.createNpolHdr
            # define absent CRPIX/CRVAL as 0.0, CDELT as 1.0.
            crpix=np.array([float(x.header.get(f"CRPIX{j}",0.0)) for j in (1,2)])
            crval=np.array([float(x.header.get(f"CRVAL{j}",0.0)) for j in (1,2)])
            cdelt=np.array([float(x.header.get(f"CDELT{j}",1.0)) for j in (1,2)])
            if not np.isfinite([*crpix,*crval,*cdelt]).all() or np.any(cdelt==0):raise ValueError("bad lookup grid")
            result.append(interpolate(data,xy,crpix,crval,cdelt));used.append(i)
    if not any(i is not None for i in used):raise ValueError("no chip lookup axes")
    return np.column_stack(result),used


def convert(p,header,idc,d2im,npol):
    det=image_to_detector(p,header)
    if np.any(det<1) or np.any(det>np.asarray(idc["shape"])):raise ValueError("centroid outside IDCTAB domain")
    d2,di=lookup(d2im,idc["chip"],det,allow_missing_axis=True)
    corrected=det+d2
    ideal_poly=polynomial(corrected-idc["xyref"],idc["coeff"],idc["order"])
    # STWCS NPOL conversion uses inverse(IDC first-order/scale);
    # native NPOL offsets are in corrected pixels. Evaluate at the D2IM
    # position, then add scale*offset in the IDC ideal arcsecond plane.
    fine,ni=lookup(npol,idc["chip"],corrected)
    ideal=ideal_poly+idc["scale"]*fine
    planar,spherical,body=orient(ideal,idc["ref"],idc["theta"],idc["parity"])
    return {"detector_xy_fits":det,"d2im_pixels":d2,"npol_corrected_pixels":fine,
            "ideal_arcsec":ideal,"polynomial_only_arcsec":ideal_poly,
            "planar_v2v3_arcsec":planar,"spherical_v2v3_arcsec":spherical,"body_direction":body,
            "d2im_extensions":di,"npol_extensions":ni}


def selftest():
    points=np.array([[2.,3.],[4.,5.]])
    assert np.array_equal(image_to_detector(points,{"LTV1":-10,"LTV2":-20}),[[13,24],[15,26]])
    coeff=np.array([[0,0],[0,2],[3,0],[0,0],[.5,0],[0,0]])
    assert np.allclose(polynomial(points,coeff,2),[[9,6],[22,10]])
    grid=np.array([[0.,1.],[2.,3.]])
    assert np.allclose(interpolate(grid,[[1.5,1.5]],np.ones(2),np.ones(2),np.ones(2)),[1.5])
    assert np.allclose(interpolate(grid,[[96.,96.]],np.zeros(2),np.zeros(2),np.full(2,64.)),[1.5])
    try:interpolate(grid,[[0.,1.]],np.ones(2),np.ones(2),np.ones(2))
    except ValueError:pass
    else:raise ValueError("lookup bounds regression")
    p,s,v=orient(np.array([[0.,0.],[1.,2.]]),[10.,20.],0.,-1)
    assert np.allclose(p,[[10,20],[9,22]]) and np.allclose(s[0],[10,20],atol=1e-10)
    assert np.allclose(np.linalg.norm(v,axis=1),1)
    print("Synthetic polynomial, subarray, lookup and orientation tests PASS",flush=True)


def inspect_image(raw,name,points_by_chip,refs,siaf,out):
    with fits.open(io.BytesIO(raw),memmap=False) as h:
        ph=h[0].header
        if ph["INSTRUME"]!="WFC3" or ph["DETECTOR"]!="UVIS":raise ValueError("not WFC3 UVIS")
        filt=str(ph["FILTER"]).strip().upper()
        local={}
        for key in ("IDCTAB","D2IMFILE","NPOLFILE"):
            fname=str(ph[key]).split("$")[-1].strip()
            if not re.fullmatch(r"[a-zA-Z0-9_]+\.fits",fname):raise ValueError("unsupported reference file")
            path=out/"references"/fname
            data=fetch(CRDS+fname,path)
            if fname in PILOT_REFERENCE_SHA and sha(data)!=PILOT_REFERENCE_SHA[fname]:
                raise ValueError("pilot reference digest mismatch")
            local[key]=path
            refs[fname]={"url":CRDS+fname,"sha256":sha(data),"bytes":len(data)}
        results=[]
        for ext in h:
            if ext.name!="SCI" or ext.data is None:continue
            chip=int(ext.header["CCDCHIP"]);imset=int(ext.header["EXTVER"])
            idc=read_idc(local["IDCTAB"],chip,filt,siaf[chip]);op=siaf[chip]
            if points_by_chip is None:
                ny,nx=ext.data.shape
                p=np.array([(x,y) for y in np.linspace(ny*.2,ny*.8,3) for x in np.linspace(nx*.2,nx*.8,3)])
                ids=[f"grid-{i}" for i in range(len(p))]
            else:
                matched=points_by_chip.get(imset,[])
                if not matched:continue
                p=np.array([x["pixel"] for x in matched]);ids=[x["source_id"] for x in matched]
            record={"chip":chip,"imset":imset,"filter":filt,"idc":{k:v for k,v in idc.items() if k!="coeff"},
                    "siaf":{k:v for k,v in op.items() if k!="coeff"},"image_shape":list(ext.data.shape),
                    "ltv":[float(ext.header.get("LTV1",0)),float(ext.header.get("LTV2",0))],
                    "vafactor_header":ext.header.get("VAFACTOR"),"status":"DIAGNOSTIC_ONLY"}
            # Check table anchors and first-order coefficients against header
            # metadata (not celestial CRVAL/CD). Report disagreement, do not fit.
            fields={"IDCXREF":idc["xyref"][0],"IDCYREF":idc["xyref"][1],"IDCV2REF":idc["ref"][0],
                    "IDCV3REF":idc["ref"][1],"IDCTHETA":idc["theta"],"IDCSCALE":idc["scale"],
                    "OCX10":idc["coeff"][1,0],"OCX11":idc["coeff"][2,0],
                    "OCY10":idc["coeff"][1,1],"OCY11":idc["coeff"][2,1]}
            record["header_minus_table"]={k:float(ext.header[k])-v for k,v in fields.items() if k in ext.header}
            record["siaf_minus_idc_ref_pixel"]=(np.asarray(op["xyref"])-idc["xyref"]).tolist()
            record["siaf_minus_idc_ref_arcsec"]=(np.asarray(op["ref"])-idc["ref"]).tolist()
            record["siaf_minus_idc_theta_deg"]=op["theta"]-idc["theta"]
            # SIAF comparison at equal offsets from each own fiducial, not
            # a claim that detector and SIAS absolute pixel origins agree.
            rows=[]
            for id_,xy in zip(ids,p,strict=True):
                item={"id":id_,"pixel_zero_based":xy.tolist(),"status":"UNAVAILABLE"}
                try:
                    v=convert(xy[None,:],ext.header,idc,local["D2IMFILE"],local["NPOLFILE"])
                    op_ideal=polynomial(v["detector_xy_fits"]-idc["xyref"],op["coeff"],op["order"])
                    op_v,_,_=orient(op_ideal,op["ref"],op["theta"],op["parity"])
                    item.update({k:(a[0].tolist() if isinstance(a,np.ndarray) else a) for k,a in v.items()})
                    item["siaf_operational_equal_offset_v2v3_arcsec"]=op_v[0].tolist()
                    item["siaf_minus_science_planar_arcsec"]=(op_v-v["planar_v2v3_arcsec"])[0].tolist()
                    # Independent embedded detector-only lookup audit. No
                    # celestial transform, CD/CRVAL, VAFACTOR or FGS used.
                    try:
                        w=WCS(ext.header,fobj=h)
                        embedded=np.asarray(w.det2im(xy[None,:]+1,1))-(xy[None,:]+1)
                        item["embedded_d2im_minus_reference_pixels"]=(embedded-v["d2im_pixels"])[0].tolist()
                        no_npol=w.deepcopy();no_npol.cpdis1=None;no_npol.cpdis2=None
                        delta=np.asarray(w.pix2foc(xy[None,:]+1,1))-np.asarray(no_npol.pix2foc(xy[None,:]+1,1))
                        first=np.array([[ext.header["OCX11"],ext.header["OCX10"]],
                                        [ext.header["OCY11"],ext.header["OCY10"]]])
                        item["embedded_npol_minus_reference_ideal_arcsec"]=(delta@first.T-idc["scale"]*v["npol_corrected_pixels"])[0].tolist()
                    except Exception as e:item["embedded_lookup_audit_error"]=str(e)
                    item["status"]="BODY_DIRECTION_DIAGNOSTIC"
                except Exception as e:item["reason"]=str(e)
                rows.append(item)
            record["points"]=rows
            results.append(record)
    return {"image":name,"sha256":sha(raw),"reference_files":{k:v.name for k,v in local.items()},"chips":results}


def main():
    selftest()
    if sys.argv[1:]==["--self-test"]:return
    if len(sys.argv) not in (4,5):raise SystemExit("usage: map-jpl-hst-pixel-v2v3.py --pilot ZIP OUTPUT | --fixed SOURCE REGISTRATION OUTPUT")
    mode=sys.argv[1];source=pathlib.Path(sys.argv[2]);out=pathlib.Path(sys.argv[-1]);out.mkdir(parents=True,exist_ok=True)
    (out/"references").mkdir(exist_ok=True)
    raw=fetch(SIAF_URL,out/"references/siaf.dat-1.90",2_000_000)
    if hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()!=SIAF_GIT_BLOB:raise ValueError("SIAF blob mismatch")
    siaf=read_siaf(raw)
    refs={"siaf.dat-1.90":{"url":SIAF_URL,"sha256":sha(raw),"bytes":len(raw),"git_blob":SIAF_GIT_BLOB}}
    results=[]
    def record(data,name,points):
        try:result=inspect_image(data,name,points,refs,siaf,out)
        except Exception as e:result={"image":name,"sha256":sha(data),"status":"UNAVAILABLE","reason":str(e)}
        results.append(result)
        write(out/"report.json",{"mode":mode,"references":refs,"results":results,"admission":"DIAGNOSTIC_ONLY",
            "instrument_covariance":None,"pixel_to_body_calibration_verified":False,
            "note":"No celestial WCS or FGS attitude used in mapping. SIAF comparison at equal fiducial-relative offsets is operational only. Full calibration, subarray mapping, lookup convention, epoch alignment and uncertainty require audit."})
    if mode=="--pilot":
        if sha(source.read_bytes())!=PILOT_SHA:raise ValueError("pilot digest mismatch")
        with zipfile.ZipFile(source) as z:
            if z.testzip():raise ValueError("pilot CRC")
            inv=json.loads(z.read("pilot-inventory.json"))
            for r in inv["records"]:
                name=r["uri"].split("/")[-1]
                if not name.endswith("_flt.fits"):continue
                data=z.read(name)
                if sha(data)!=r["sha256"]:raise ValueError("pilot member hash")
                record(data,name,None)
    elif mode=="--fixed":
        registration=pathlib.Path(sys.argv[3])
        selraw=(source/"selection.json").read_bytes()
        sel=json.loads(selraw);inv=json.loads((source/"inventory.json").read_bytes())
        if sel["manifest_sha256"]!=sha(MANIFEST.read_bytes()) or inv["selection_sha256"]!=sha(selraw):raise ValueError("control selection identity mismatch")
        files={p["filename"]:p for p in inv["products"]}
        for r in sel["selected"]:
            name=r["root"]+"_flc.fits";data=(source/"fits"/name).read_bytes()
            if files[name]["status"]!="retrieved" or sha(data)!=files[name]["sha256"]:raise ValueError("control source mismatch")
            m=registration/(r["root"]+"-matches.json")
            if not m.exists():
                results.append({"image":name,"status":"UNAVAILABLE","reason":"no independent registered stars"});continue
            points={}
            for x in json.loads(m.read_bytes()):points.setdefault(int(x["chip"]),[]).append(x)
            record(data,name,points)
    else:raise ValueError("unknown mode")
    write(out/"report.json",{"mode":mode,"references":refs,"results":results,"admission":"DIAGNOSTIC_ONLY",
        "instrument_covariance":None,"pixel_to_body_calibration_verified":False})
    n=sum(p["status"]=="BODY_DIRECTION_DIAGNOSTIC" for r in results for c in r.get("chips",[]) for p in c["points"])
    print(f"Mapped {n} diagnostic directions across {len(results)} images; full calibration unverified.",flush=True)
    if not n:raise SystemExit("no usable instrument directions; evidence retained")


if __name__=="__main__":main()
