"""Download county-level data for all 95 Tennessee counties (no API key):
  * ACS 5-year detailed tables 2010-2024 (all counties + state, for like-for-like comparison)
  * Decennial 2000 SF1/SF3, 2010 SF1, 2020 DHC (counties, state, US)
  * County population estimates 1970-2025 (www2.census.gov files)
  * County Business Patterns 1986-2011 (zips, TN rows kept) and 2012-2023 (data.census.gov)
  * County boundaries from TIGERweb (GeoJSON)
"""
import io, os, sys, zipfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_tables import http, ACS_TABLES, DEC, ROOT

RAW = os.path.join(ROOT, "raw", "county")
os.makedirs(RAW, exist_ok=True)
T = "https://data.census.gov/api/access/data/table?g={g}&id={id}"
M = "https://api.census.gov/data/{path}/groups/{t}.json"
GEOS = {"co": "040XX00US47$0500000", "tn": "040XX00US47"}
ACS5_YEARS = list(range(2010, 2025))
SF3_2000 = ["P053", "P087", "P037", "H085", "H063", "P021", "P077", "P082"]
W = "https://www2.census.gov/programs-surveys/"
POP_FILES = {
    "e7079co.txt": W + "popest/tables/1900-1980/counties/totals/e7079co.txt",
    "e8089co.txt": W + "popest/tables/1980-1990/counties/totals/e8089co.txt",
    "99c8_47.txt": W + "popest/tables/1990-2000/counties/totals/99c8_47.txt",
    "co-est00int-tot.csv": W + "popest/datasets/2000-2010/intercensal/county/co-est00int-tot.csv",
    "co-est2020-alldata.csv": W + "popest/datasets/2010-2020/counties/totals/co-est2020-alldata.csv",
    "co-est2025-alldata.csv": W + "popest/datasets/2020-2025/counties/totals/co-est2025-alldata.csv",
    "tn_counties.geojson": "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/1/query"
                           "?where=STATE%3D%2747%27&outFields=GEOID,NAME,BASENAME&outSR=4326&maxAllowableOffset=0.004&f=geojson",
}


def save(name, url):
    path = os.path.join(RAW, name)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return name, "cached"
    body = http(url)
    open(path, "wb").write(body if body is not None else b"null")
    return name, "ok" if body is not None else "missing"


def cbp_zip(y):
    """Keep only Tennessee county rows from the national county CBP file."""
    yy = str(y)[2:]
    out = os.path.join(RAW, f"cbp{yy}co_tn.csv")
    if os.path.exists(out):
        return out, "cached"
    body = http(W + f"cbp/datasets/{y}/cbp{yy}co.zip")
    z = zipfile.ZipFile(io.BytesIO(body))
    txt = z.read(z.namelist()[0]).decode("latin1")
    lines = txt.splitlines()
    keep = [lines[0]] + [l for l in lines[1:] if l.replace('"', "").startswith("47,")]
    open(out, "w", encoding="latin1").write("\n".join(keep))
    return out, "ok"


def jobs():
    for k, v in POP_FILES.items():
        yield k, v
    for y in ACS5_YEARS:
        for t in ACS_TABLES:
            for g, gid in GEOS.items():
                yield f"acs5_{y}_{t}_{g}.json", T.format(g=gid, id=f"ACSDT5Y{y}.{t}")
            yield f"meta_acs5_{y}_{t}.json", M.format(path=f"{y}/acs/acs5", t=t)
    for y, (pre, path, tables) in DEC.items():
        for t in tables:
            yield f"dec{y}_{t}_co.json", T.format(g=GEOS["co"], id=f"{pre}.{t}")
    for t in SF3_2000:
        for g, gid in {**GEOS, "us": "010XX00US"}.items():
            yield f"sf3_2000_{t}_{g}.json", T.format(g=gid, id=f"DECENNIALSF32000.{t}")
        yield f"meta_sf3_2000_{t}.json", M.format(path="2000/dec/sf3", t=t)
    for y in range(2012, 2024):
        yield f"cbp{y}_co.json", T.format(g=GEOS["co"], id=f"CBP{y}.CB{str(y)[2:]}00CBP")


if __name__ == "__main__":
    stats = {}
    with ThreadPoolExecutor(6) as ex:
        for name, st in ex.map(lambda a: save(*a), list(jobs())):
            stats[st] = stats.get(st, 0) + 1
            if st == "missing":
                print("not published:", name)
        for name, st in ex.map(cbp_zip, range(1986, 2012)):
            stats["cbp_" + st] = stats.get("cbp_" + st, 0) + 1
    print(stats)
