"""Acquire a fixed seven-exposure HST pilot, without computing model residuals.

Selection: earliest F547M exposure per registered campaign having public
RAW, FLT, SPT, JIT, JIF products. Source: verified MAST artifact 17039051757.
This is acquisition and instrument/provenance feasibility, NOT admission.
"""
import hashlib
import json
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from astropy.io import fits

ENDPOINT = "https://mast.stsci.edu/api/v0.1/Download/file"
METADATA_SHA256 = "f4335076757e3766e58fdf985669f91388006be1f90e032964b529067f8f0b1a"
# (NAIF system, MAST obsid, exposure root, UTC MJD start, FLT size, JIF size)
PILOT = [
    (7, 232955508, "ifcu01d6q", 60623.295044872684, 2862720, 17280),
    (7, 355583195, "ifmk01ssq", 60971.30683966435, 2862720, 17280),
    (7, 454290198, "ifv101abq", 61332.03750061343, 2923200, 17280),
    (8, 229377424, "if3p22akq", 60546.03989158565, 2862720, 17280),
    (8, 292734850, "if3p56z8q", 60854.36356010417, 2862720, 34560),
    (8, 313695220, "ifcu22d4q", 60911.14607357639, 2862720, 17280),
    (8, 453538931, "ifmk22bcq", 61283.171260219904, 2923200, 17280),
]


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def download(url, path):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    url, headers={"User-Agent": "ASTRA-research/1.0"}), timeout=90) as response:
                raw = response.read(32 * 1024 * 1024 + 1)
            if len(raw) > 32 * 1024 * 1024:
                raise ValueError("unexpected pilot product size")
            path.write_bytes(raw)
            return
        except (urllib.error.URLError, TimeoutError) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code not in (429, 500, 502, 503, 504):
                raise
            if attempt == 3:
                raise
            time.sleep(2 ** attempt * 5)


def main():
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    records, failures = [], []
    for target, obsid, root, mjd, flt_size, jif_size in PILOT:
        specs = [
            (root + "_raw.fits", 567360),
            (root + "_flt.fits", flt_size),
            (root + "_spt.fits", 103680),
            (root[:-1] + "j_jit.fits", 14400),
            (root[:-1] + "j_jif.fits", jif_size),
        ]
        for name, size in specs:
            uri = "mast:HST/product/" + name
            url = ENDPOINT + "?" + urllib.parse.urlencode({"uri": uri})
            path = out / name
            record = {"target": target, "obsid": obsid, "root": root, "metadata_mjd_start": mjd,
                      "uri": uri, "url": url, "catalogue_bytes": size,
                      "retrieved_utc": datetime.now(timezone.utc).isoformat()}
            try:
                download(url, path)
                raw = path.read_bytes()
                record.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                              catalogue_size_match=len(raw) == size)
                if len(raw) != size:
                    raise ValueError("archive size differs from frozen catalogue")
                with fits.open(path, checksum=True, memmap=False) as hdus:
                    hdus.verify("exception")
                    header = hdus[0].header
                    record["headers"] = {k: str(header[k]) for k in (
                        "ROOTNAME", "TARGNAME", "PROPOSID", "INSTRUME", "DETECTOR",
                        "FILTER", "EXPSTART", "EXPEND", "DATE-OBS", "TIME-OBS",
                        "RA_TARG", "DEC_TARG", "MTFLAG", "GUIDECMD", "FGSLOCK")
                        if k in header}
                    record["hdus"] = [{"name": h.name, "shape": list(h.shape) if hasattr(h, "shape") else None}
                                      for h in hdus]
                    if name.endswith("_flt.fits"):
                        if not any(h.name == "SCI" and h.data is not None and h.data.ndim == 2 for h in hdus):
                            raise ValueError("no calibrated science image")
                        if not any(h.name == "DQ" and h.data is not None for h in hdus):
                            raise ValueError("no data quality image")
                        record["wcs_header_only"] = [
                            {k: str(h.header[k]) for k in ("WCSNAME", "RADESYS", "CRVAL1",
                                                          "CRVAL2", "WCSTYPE", "WCSAXES")
                             if k in h.header} for h in hdus if h.name == "SCI"]
                record["status"] = "retrieved_not_astrometrically_reduced"
            except Exception as error:
                record["status"] = "failed"
                record["error"] = str(error)
                failures.append(name)
            records.append(record)
            write_json(out / "pilot-inventory.json", {
                "metadata_zip_sha256": METADATA_SHA256, "records": records, "failures": failures,
                "primary_admitted_observations": 0, "primary_admitted_groups": {"7": 0, "8": 0}})
    print(f"Pilot: {len(records) - len(failures)}/{len(records)} products retrieved and FITS checked")
    if failures:
        raise SystemExit("Pilot incomplete; preserve all successful products and failure ledger")


if __name__ == "__main__":
    main()
