"""Download ACS 1-year, Decennial and County Business Patterns tables for Tennessee
and the United States from data.census.gov's public table service (no API key),
plus each table's variable labels from api.census.gov's keyless metadata.

Raw responses are cached under raw/acs/ so reruns only fetch what is missing.
"""
import json, os, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw", "acs")
os.makedirs(RAW, exist_ok=True)

GEOS = {"tn": "040XX00US47", "us": "010XX00US"}
ACS_YEARS = [y for y in range(2010, 2026) if y != 2020]  # no standard 2020 1-year release
ACS_TABLES = [
    "B01003", "B01002", "B01001", "B05002", "C16001", "B07003", "B21001",
    "B19013", "B19113", "B19301", "B17001",
    "B15002",
    "B23025", "B08301", "B08013", "B24080",
    "B25001", "B25002", "B25003", "B25077", "B25064", "B25035",
    "B27001", "B18101",
    "B11001", "B25010",
    "B03002",
]
DEC = {  # dataset id prefix, metadata path, tables
    2000: ("DECENNIALSF12000", "2000/dec/sf1", ["P001", "P013", "H001", "H003", "H004", "P015", "P017", "P004", "P012"]),
    2010: ("DECENNIALSF12010", "2010/dec/sf1", ["P1", "P13", "H1", "H3", "H4", "P18", "P17", "P5", "P12"]),
    2020: ("DECENNIALDHC2020", "2020/dec/dhc", ["P1", "P13", "H1", "H3", "H4", "P16", "P17", "P5", "P12"]),
}
CBP_YEARS = list(range(2012, 2024))


def http(url):
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            body = urllib.request.urlopen(req, timeout=120).read()
            if not body:
                raise ValueError("empty response")
            return body
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None  # table not published for that year
            last = e
        except Exception as e:
            last = e
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{url}: {last}")


def job(name, url):
    path = os.path.join(RAW, name)
    if os.path.exists(path):
        return name, "cached"
    body = http(url)
    if body is None:
        open(path, "w").write("null")
        return name, "missing"
    open(path, "wb").write(body)
    return name, "ok"


def jobs():
    T = "https://data.census.gov/api/access/data/table?g={g}&id={id}"
    M = "https://api.census.gov/data/{path}/groups/{t}.json"
    for y in ACS_YEARS:
        for t in ACS_TABLES:
            for k, g in GEOS.items():
                yield f"acs{y}_{t}_{k}.json", T.format(g=g, id=f"ACSDT1Y{y}.{t}")
            yield f"meta_acs{y}_{t}.json", M.format(path=f"{y}/acs/acs1", t=t)
    for y, (pre, path, tables) in DEC.items():
        for t in tables:
            for k, g in GEOS.items():
                yield f"dec{y}_{t}_{k}.json", T.format(g=g, id=f"{pre}.{t}")
            yield f"meta_dec{y}_{t}.json", M.format(path=path, t=t)
    for y in CBP_YEARS:
        yy = str(y)[2:]
        for k, g in GEOS.items():
            yield f"cbp{y}_{k}.json", T.format(g=g, id=f"CBP{y}.CB{yy}00CBP")


if __name__ == "__main__":
    todo = list(jobs())
    stats = {}
    with ThreadPoolExecutor(6) as ex:
        for name, status in ex.map(lambda a: job(*a), todo):
            stats[status] = stats.get(status, 0) + 1
            if status == "missing":
                print("not published:", name)
    print(stats)
