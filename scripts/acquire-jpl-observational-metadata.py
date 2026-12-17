"""Acquire public MAST observation metadata; never score pointings as astrometry."""
import hashlib
import json
import pathlib
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
REGISTER = ROOT / "tests/fixtures/jpl-observational-source-register-v1.json"
API = "https://mast.stsci.edu/api/v0/invoke"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def query(out, name, service, params):
    rows = []
    page = 1
    while True:
        request = {"service": service, "params": params, "format": "json",
                   "pagesize": 1000, "page": page}
        body = urllib.parse.urlencode({"request": json.dumps(request)}).encode()
        with urllib.request.urlopen(urllib.request.Request(
                API, data=body, headers={"User-Agent": "ASTRA-research/1.0",
                                        "Content-Type": "application/x-www-form-urlencoded"}),
                timeout=120) as response:
            raw = response.read()
        stem = out / f"{name}-{page:03d}"
        stem.with_suffix(".json").write_bytes(raw)
        write_json(stem.with_suffix(".meta.json"), {
            "url": API, "request": request, "request_sha256": digest(body),
            "response_sha256": digest(raw),
            "retrieved_utc": datetime.now(timezone.utc).isoformat()})
        data = json.loads(raw)
        if data.get("status") != "COMPLETE" or not isinstance(data.get("data"), list):
            raise ValueError(f"MAST request incomplete: {name} page {page}")
        rows.extend(data["data"])
        paging = data.get("paging") or {}
        pages = paging.get("pagesFiltered")
        if pages is not None:
            if page >= int(pages):
                break
        elif len(data["data"]) < 1000:
            break
        page += 1
        if page > 100:
            raise ValueError("unexpected pagination limit")
    return rows


def main():
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    register = json.loads(REGISTER.read_bytes())
    all_rows = {}
    for program in register["hst"]["programs"]:
        rows = query(out, "observations-" + program, "Mast.Caom.Filtered", {
            "columns": "*", "filters": [
                {"paramName": "obs_collection", "values": ["HST"]},
                {"paramName": "proposal_id", "values": [program]},
                {"paramName": "target_name", "values": ["URANUS-MAPS", "NEPTUNE-MAPS"]}]})
        if not rows:
            raise ValueError(f"empty observation query: {program}")
        for row in rows:
            key = str(row["obsid"])
            if key in all_rows and all_rows[key] != row:
                raise ValueError(f"conflicting obsid: {key}")
            all_rows[key] = row
    # Metadata discovery only: select by registered program/target and actual
    # MJD interval, not pointing RA/Dec, candidate residual or nominal orbit.
    groups = []
    selected = set()
    for g in register["hst"]["groups"]:
        target = "URANUS-MAPS" if g["target"] == 7 else "NEPTUNE-MAPS"
        start = (datetime.fromisoformat(g["start_ut_date"]) - datetime(1858, 11, 17)).days
        end = (datetime.fromisoformat(g["end_ut_date"]) - datetime(1858, 11, 17)).days + 1
        ids = sorted(key for key, row in all_rows.items()
                     if str(row.get("proposal_id")) == g["program"]
                     and str(row.get("target_name", "")).upper() == target
                     and row.get("t_min") is not None
                     and start <= float(row["t_min"]) < end
                     and row.get("t_max") is not None
                     and float(row["t_max"]) >= float(row["t_min"])
                     and row.get("dataRights") == "PUBLIC"
                     and int(row.get("calib_level", -1)) >= 0)
        groups.append({"target": g["target"], "program": g["program"],
                       "start_ut_date": g["start_ut_date"], "obsids": ids,
                       "candidate_metadata_count": len(ids)})
        selected.update(ids)
    if any(not g["obsids"] for g in groups):
        write_json(out / "candidate-groups.json", groups)
        raise ValueError("one or more registered campaigns have no public MAST metadata")
    products = {}
    ids = sorted(selected)
    for i in range(0, len(ids), 20):
        rows = query(out, f"products-{i // 20:03d}", "Mast.Caom.Products",
                     {"obsid": ",".join(ids[i:i+20])})
        for row in rows:
            uri = row.get("dataURI")
            if uri:
                products.setdefault(uri, row)
    # Product list only, no pixels, no astrometric reduction or claims.
    write_json(out / "candidate-groups.json", groups)
    write_json(out / "observations.json", [all_rows[k] for k in ids])
    write_json(out / "products.json", [products[k] for k in sorted(products)])
    hashes = {p.name: digest(p.read_bytes()) for p in sorted(out.iterdir()) if p.is_file()}
    write_json(out / "inventory.json", {
        "register_sha256": digest(REGISTER.read_bytes()),
        "files_sha256": hashes, "campaigns": len(groups),
        "metadata_rows": len(ids), "product_uris": len(products),
        "primary_admitted_observations": 0, "primary_admitted_groups": {"7": 0, "8": 0},
        "status": "DISCOVERY_ONLY", "decision": "INCONCLUSIVE"})
    print(f"Metadata only: {len(ids)} observation records; {len(products)} product URIs")


if __name__ == "__main__":
    main()
