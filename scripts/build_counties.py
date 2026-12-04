"""Build county-level time series for all 95 Tennessee counties, plus matching
Tennessee series (ACS 5-year, decennial) used as the comparison line when a
county is selected. Writes data/tn_counties.json, data/tn_counties_long.csv and
the page bundle data.js (state + counties + map boundaries)."""
import csv, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B  # noqa: E402

ROOT = B.ROOT
CO = os.path.join(ROOT, "raw", "county")
ACS5_YEARS = list(range(2010, 2025))
SRC5 = "American Community Survey 5-Year Estimates (data.census.gov), plotted at the final year of each 5-year period"
SRCD = "Decennial Census 2000 SF1/SF3, 2010 SF1, 2020 DHC (data.census.gov)"
SRCP = "Population Estimates Program: county intercensal & vintage 2025 estimates"
SRCC = "County Business Patterns (www2.census.gov files & data.census.gov)"


class Multi:
    """One data.census.gov response holding one or more geographies."""

    def __init__(self, path, meta_path):
        self.rows, self.labels = {}, {}
        if not os.path.exists(path):
            return
        d = json.load(open(path))
        if not d:
            return
        data = d["response"]["data"]
        hdr = data[0]
        for row in data[1:]:
            r = dict(zip(hdr, row))
            vals = {}
            for k, x in r.items():
                try:
                    vals[k] = float(x)
                except (TypeError, ValueError):
                    pass
            self.rows[r["GEO_ID"][-5:] if r["GEO_ID"].startswith("05") else "tn"] = vals
        if os.path.exists(meta_path):
            m = json.load(open(meta_path))
            if m:
                for k, v in m["variables"].items():
                    if re.search(r"(\d+E|\d+N|\d{3,})$", k):
                        self.labels[k] = B.norm(v["label"])

    def view(self, geo):
        if geo not in self.rows:
            return None
        return View(self.rows[geo], self.labels)


class View:
    def __init__(self, v, labels):
        self.v = v
        self.labels = {k: l for k, l in labels.items() if k in v}

    def code(self, c):
        x = self.v.get(c)
        return None if x is None or x < -1e8 else x

    def lab(self, pattern):
        hits = [self.v[k] for k, l in self.labels.items() if re.fullmatch(pattern, l)]
        return sum(hits) if hits else None


_cache = {}


def load(kind, y, t, g):
    """kind: acs5 | dec | sf3. g: 'co' (all counties) or 'tn'."""
    if kind == "acs5":
        p, m = f"{CO}/acs5_{y}_{t}_{g}.json", f"{CO}/meta_acs5_{y}_{t}.json"
    elif kind == "sf3":
        p, m = f"{CO}/sf3_2000_{t}_{g}.json", f"{CO}/meta_sf3_2000_{t}.json"
    else:  # decennial: counties in raw/county, state in raw/acs (with metadata)
        p = f"{CO}/dec{y}_{t}_co.json" if g == "co" else f"{B.RAW}/dec{y}_{t}_tn.json"
        m = f"{B.RAW}/meta_dec{y}_{t}.json"
    key = (p, m)
    if key not in _cache:
        _cache[key] = Multi(p, m)
    return _cache[key]


def safe(fn, *a):
    try:
        v = fn(*a)
        return None if v is None else round(v, 2)
    except Exception:
        return None


# Metric specs: chart id -> list of (series label, source kind, table, fn(view) -> value)
U18 = [3, 4, 5, 6, 27, 28, 29, 30]
O65 = [20, 21, 22, 23, 24, 25, 44, 45, 46, 47, 48, 49]
LF = r"total!!in labor force!!civilian labor force"
ACS5 = {
    "medage": ("B01002", lambda t: t.code("B01002_001E")),
    "u18": ("B01001", lambda t: sum(t.code(f"B01001_{i:03d}E") for i in U18) / t.code("B01001_001E") * 100),
    "o65": ("B01001", lambda t: sum(t.code(f"B01001_{i:03d}E") for i in O65) / t.code("B01001_001E") * 100),
    "foreign": ("B05002", lambda t: B.ratio(t.lab("total!!foreign[- ]born"), t.lab("total"))),
    "lang": ("C16001", lambda t: 100 - B.ratio(t.lab(r"total!!(speak only english|english only)"), t.lab("total"))),
    "mobility": ("B07003", lambda t: 100 - B.ratio(t.lab("total!!same house 1 year ago"), t.lab("total"))),
    "veterans": ("B21001", lambda t: B.ratio(t.lab("total!!veteran"), t.lab("total"))),
    "mhi": ("B19013", lambda t: t.code("B19013_001E")),
    "mfi": ("B19113", lambda t: t.code("B19113_001E")),
    "pci": ("B19301", lambda t: t.code("B19301_001E")),
    "pov": ("B17001", lambda t: B.ratio(t.lab("total!!income in the past 12 months below poverty level"), t.lab("total"))),
    "ba": ("B15002", lambda t: B.ratio(t.lab(r"total!!(male|female)!!(bachelor|master|professional|doctorate).*"), t.lab("total"))),
    "hs": ("B15002", lambda t: B.ratio(t.lab(r"total!!(male|female)!!(high school graduate|some college|associate|bachelor|master|professional|doctorate).*"), t.lab("total"))),
    "emprate": ("B23025", lambda t: B.ratio(t.lab(LF + "!!employed"), t.lab("total"))),
    "unemp": ("B23025", lambda t: B.ratio(t.lab(LF + "!!unemployed"), t.lab(LF))),
    "wfh": ("B08301", lambda t: B.ratio(t.lab(r"total!!worked (at|from) home"), t.lab("total"))),
    "hu": ("B25001", lambda t: t.code("B25001_001E")),
    "own": ("B25003", lambda t: B.ratio(t.lab("total!!owner occupied"), t.lab("total"))),
    "vacancy": ("B25002", lambda t: B.ratio(t.lab("total!!vacant"), t.lab("total"))),
    "value": ("B25077", lambda t: t.code("B25077_001E")),
    "rent": ("B25064", lambda t: t.code("B25064_001E")),
    "unins": ("B27001", lambda t: B.ratio(t.lab(r".*no health insurance coverage"), t.lab("total"))),
    "disab": ("B18101", lambda t: B.ratio(t.lab(r".*with a disability"), t.lab("total"))),
    "hh": ("B11001", lambda t: t.code("B11001_001E")),
    "hhsize": ("B25010", lambda t: t.code("B25010_001E")),
    "alone": ("B11001", lambda t: B.ratio(t.lab("total!!nonfamily households!!householder living alone"), t.lab("total"))),
    "married": ("B11001", lambda t: B.ratio(t.lab(r"total!!family households!!married-couple (family|household)"), t.lab("total"))),
    "hispn": ("B03002", lambda t: t.lab("total!!hispanic or latino")),
    "cls_priv": ("B24080", lambda t: B.ratio(t.lab(r"total!!(male|female)!!private (for-profit|not-for-profit) wage and salary workers"), t.lab("total"))),
    "cls_gov": ("B24080", lambda t: B.ratio(t.lab(r"total!!(male|female)!!(local|state|federal) government workers"), t.lab("total"))),
    "cls_self": ("B24080", lambda t: B.ratio(t.lab(r"total!!(male|female)!!self-employed in own not incorporated business workers( and unpaid family workers)?"), t.lab("total"))),
}
RACE = [("Hispanic or Latino", r"total!!hispanic or latino"),
        ("White alone, not Hispanic", r"total!!not hispanic or latino!!(population of one race!!)?white alone"),
        ("Black alone, not Hispanic", r"total!!not hispanic or latino!!(population of one race!!)?black or african american alone"),
        ("Asian alone, not Hispanic", r"total!!not hispanic or latino!!(population of one race!!)?asian alone"),
        ("Two or more races, not Hispanic", r"total!!not hispanic or latino!!two or more races")]
for name, pat in RACE:
    ACS5["race_" + name] = ("B03002", lambda t, p=pat: B.ratio(t.lab(p), t.lab("total")))


def acs5_series(key, geo):
    table, fn = ACS5[key]
    pts = []
    for y in ACS5_YEARS:
        m = load("acs5", y, table, "co" if geo != "tn" else "tn")
        v = m.view(geo)
        val = safe(fn, v) if v else None
        if val is not None:
            pts.append([y, val])
    return pts


DEC = {  # key -> (table by year, fn(view, year))
    "pop": ({2000: "P001", 2010: "P1", 2020: "P1"}, lambda t, y: t.lab("total")),
    "medage": ({2000: "P013", 2010: "P13", 2020: "P13"}, lambda t, y: t.v[sorted(t.labels)[0]]),
    "u18": ({2000: "P012", 2010: "P12", 2020: "P12"}, lambda t, y: B.age_share(t, y, 0, 17)),
    "o65": ({2000: "P012", 2010: "P12", 2020: "P12"}, lambda t, y: B.age_share(t, y, 65, 200)),
    "hu": ({2000: "H001", 2010: "H1", 2020: "H1"}, lambda t, y: t.lab("total")),
    "own": ({2000: "H004", 2010: "H4", 2020: "H4"}, lambda t, y: B.ratio(t.lab(r"total!!(owner occupied|owned .*)"), t.lab("total"))),
    "vacancy": ({2000: "H003", 2010: "H3", 2020: "H3"}, lambda t, y: B.ratio(t.lab("total!!vacant"), t.lab("total"))),
    "hh": ({2000: "P015", 2010: "P18", 2020: "P16"}, lambda t, y: t.lab("total")),
    "alone": ({2010: "P18", 2020: "P16"}, lambda t, y: B.ratio(t.lab("total!!nonfamily households!!householder living alone"), t.lab("total"))),
    "hhsize": ({2000: "P017", 2010: "P17"}, lambda t, y: t.v[sorted(t.labels)[0]]),
    "hispn": ({2000: "P004", 2010: "P5", 2020: "P5"}, lambda t, y: t.lab("total!!hispanic or latino")),
}
for name, pat in RACE:
    DEC["race_" + name] = ({2000: "P004", 2010: "P5", 2020: "P5"}, lambda t, y, p=pat: B.ratio(t.lab(p), t.lab("total")))
SF3 = {  # 2000 long-form (1999 income year for money items)
    "mhi": ("P053", 1999, lambda t: t.lab("median household income in 1999") or t.v[sorted(t.labels)[0]]),
    "mfi": ("P077", 1999, lambda t: t.v[sorted(t.labels)[0]]),
    "pci": ("P082", 1999, lambda t: t.v[sorted(t.labels)[0]]),
    "pov": ("P087", 1999, lambda t: B.ratio(t.lab("total!!income in 1999 below poverty level"), t.lab("total"))),
    "ba": ("P037", 2000, lambda t: B.ratio(t.lab(r"total!!(male|female)!!(bachelor|master|professional|doctorate).*"), t.lab("total"))),
    "hs": ("P037", 2000, lambda t: B.ratio(t.lab(r"total!!(male|female)!!(high school graduate|some college|associate|bachelor|master|professional|doctorate).*"), t.lab("total"))),
    "value": ("H085", 2000, lambda t: t.v[sorted(t.labels)[0]]),
    "rent": ("H063", 2000, lambda t: t.v[sorted(t.labels)[0]]),
    "foreign": ("P021", 2000, lambda t: B.ratio(t.lab("total!!foreign born"), t.lab("total"))),
}


def dec_series(key, geo):
    tables, fn = DEC[key]
    pts = []
    for y, t in tables.items():
        v = load("dec", y, t, "co" if geo != "tn" else "tn").view(geo)
        val = safe(fn, v, y) if v else None
        if val is not None:
            pts.append([y, val])
    return pts


def sf3_point(key, geo):
    t, yr, fn = SF3[key]
    v = load("sf3", 2000, t, "co" if geo != "tn" else "tn").view(geo)
    val = safe(fn, v) if v else None
    return [[yr, val]] if val is not None else []


# ---------------------------------------------------------------- population estimates
def county_pop():
    """geoid -> {year: pop} (July estimates) and geoid -> {year: census count}."""
    est, cen = {}, {}
    H = os.path.join(CO)
    # 1970s / 1980s: fixed-width text, FIPS code then name then values (layout read from file header)
    for f, years in (("e7079co.txt", list(range(1970, 1980))), ("e8089co.txt", list(range(1980, 1990)))):
        for line in open(os.path.join(H, f), encoding="latin1"):
            m = re.match(r"\s*(47\d{3})\s+(.*)$", line)
            if not m or m.group(1) == "47000":
                continue
            nums = [float(x) for x in re.findall(r"(?<![\w.])\d{3,}(?![\w.])", m.group(2))]
            if len(nums) < 5:
                continue
            g = m.group(1)
            block = est.setdefault(g, {})
            # files list each county twice (two rows of 5 years); detect which half by the row header
            block.setdefault("_rows_" + f, []).append(nums)
    for g, block in est.items():
        for f, years in (("e7079co.txt", list(range(1970, 1980))), ("e8089co.txt", list(range(1980, 1990)))):
            rows = block.pop("_rows_" + f, [])
            flat = [v for r in rows for v in r][:10]
            for y, v in zip(years, flat):
                if y in (1970, 1980):
                    cen.setdefault(g, {})[y] = v  # April 1 census counts
                else:
                    block[y] = v
    # 1990s: 99c8_47.txt rows "47 001 ... Anderson County  est99 ... est90 base90 census90"
    for line in open(os.path.join(H, "99c8_47.txt"), encoding="latin1"):
        m = re.match(r"\s*1\s+47(\d{3})\s+(.*)$", line)
        if not m or m.group(1) == "000":
            continue
        nums = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]{2,}", m.group(2))]
        if len(nums) >= 11:
            g = "47" + m.group(1)
            for i, y in enumerate(range(1999, 1989, -1)):
                est.setdefault(g, {})[y] = nums[i]
            cen.setdefault(g, {})[1990] = nums[10]  # April 1, 1990 estimates base
    for r in csv.DictReader(open(os.path.join(H, "co-est00int-tot.csv"), encoding="latin1")):
        if r["STATE"] == "47" and r["COUNTY"] not in ("0", "000"):
            g = "47" + r["COUNTY"].zfill(3)
            for y in range(2000, 2010):
                est.setdefault(g, {})[y] = float(r[f"POPESTIMATE{y}"])
    for f, yrs in (("co-est2020-alldata.csv", range(2010, 2020)), ("co-est2025-alldata.csv", range(2020, 2026))):
        for r in csv.DictReader(open(os.path.join(H, f), encoding="latin1")):
            if r["STATE"] == "47" and r["COUNTY"] not in ("0", "000"):
                g = "47" + r["COUNTY"].zfill(3)
                for y in yrs:
                    est.setdefault(g, {})[y] = float(r[f"POPESTIMATE{y}"])
    return est, cen


# ---------------------------------------------------------------- CBP
def county_cbp():
    out = {}
    for y in range(1986, 2012):
        p = os.path.join(CO, f"cbp{str(y)[2:]}co_tn.csv")
        for r in csv.DictReader(open(p, encoding="latin1")):
            r = {k.lower(): v for k, v in r.items()}
            ind = r.get("sic") or r.get("naics") or ""
            if set(ind) <= {"-"} and r.get("fipscty") not in ("999",) and r.get("lfo", "-") in ("-", ""):
                g = "47" + r["fipscty"].zfill(3)
                emp = float(r["emp"] or 0)
                flag = (r.get("empflag") or "").strip()
                pay = float(r["ap"] or 0)
                out.setdefault(g, {})[y] = {"est": float(r["est"]), "emp": None if flag else emp, "pay": None if flag else pay}
    for y in range(2012, 2024):
        d = json.load(open(os.path.join(CO, f"cbp{y}_co.json")))["response"]["data"]
        h = d[0]
        for row in d[1:]:
            r = dict(zip(h, row))
            naics = next((v for k, v in r.items() if re.fullmatch(r"NAICS\d{4}", k)), None)
            if naics == "00" and r.get("LFO") == "001" and r.get("EMPSZES") == "001":
                g = r["GEO_ID"][-5:]
                emp, pay = float(r["EMP"] or 0), float(r["PAYANN"] or 0)
                sup = (r.get("EMP_F") or "").strip() or emp == 0
                out.setdefault(g, {})[y] = {"est": float(r["ESTAB"]), "emp": None if sup else emp, "pay": None if sup else pay}
    return out


# ---------------------------------------------------------------- assemble
def S(name, pts, src, role="main", style="line"):
    return {"name": name, "role": role, "source": src, "style": style, "points": pts}


def charts_for(geo, est=None, cen=None, cbp=None, label="County"):
    """Return {chart_id: [series]} for a county (geo = 5-digit) or the state (geo='tn')."""
    c = {}
    a = lambda k: acs5_series(k, geo)
    d = lambda k: dec_series(k, geo)
    sf = lambda k: sf3_point(k, geo)
    if est is not None:
        e = sorted(est.items())
        c["pop"] = [S("Annual estimate (July 1)", [[y, v] for y, v in e], SRCP),
                    S("Decennial census count (April 1)", sorted({**(cen or {}), **{y: v for y, v in d("pop")}}.items()), SRCD, style="dot")]
        c["popchg"] = [S("Change from prior year", [[y, v - est[y - 1]] for y, v in e if y - 1 in est], SRCP)]
    c["medage"] = [S("ACS 5-year", a("medage"), SRC5), S("Census", d("medage"), SRCD, style="dot")]
    c["agegroups"] = [S("Under 18 (ACS 5-year)", a("u18"), SRC5, "g1"), S("65 and over (ACS 5-year)", a("o65"), SRC5, "g2"),
                      S("Under 18 (Census)", d("u18"), SRCD, "g1", "dot"), S("65 and over (Census)", d("o65"), SRCD, "g2", "dot")]
    for k in ("foreign", "mhi", "mfi", "pci", "pov", "ba", "hs", "value", "rent"):
        c[k] = [S("ACS 5-year", a(k), SRC5), S("Census 2000", sf(k), SRCD, style="dot")]
    for k in ("lang", "mobility", "veterans", "emprate", "unemp", "wfh", "unins", "disab", "married"):
        c[k] = [S("ACS 5-year", a(k), SRC5)]
    c["class"] = [S("Private wage and salary", a("cls_priv"), SRC5, "g1"), S("Government", a("cls_gov"), SRC5, "g2"),
                  S("Self-employed (not incorporated)", a("cls_self"), SRC5, "g3")]
    for k in ("hu", "own", "vacancy", "hh", "hhsize", "alone"):
        c[k] = [S("ACS 5-year", a(k), SRC5), S("Census", d(k), SRCD, style="dot")]
    c["hisp"] = [S("ACS 5-year", a("hispn"), SRC5), S("Census", d("hispn"), SRCD, style="dot")]
    c["race"] = []
    for i, (name, _) in enumerate(RACE):
        c["race"] += [S(name + " (ACS 5-year)", a("race_" + name), SRC5, f"g{i+1}"),
                      S(name + " (Census)", d("race_" + name), SRCD, f"g{i+1}", "dot")]
    if cbp is not None:
        yrs = sorted(cbp)
        c["estab"] = [S("Establishments", [[y, cbp[y]["est"]] for y in yrs], SRCC)]
        c["cbpemp"] = [S("Paid employees", [[y, cbp[y]["emp"]] for y in yrs if cbp[y]["emp"]], SRCC)]
        c["payroll"] = [S("Annual payroll", [[y, cbp[y]["pay"] * 1000] for y in yrs if cbp[y]["pay"]], SRCC)]
        c["avgpay"] = [S("Average pay", [[y, round(cbp[y]["pay"] * 1000 / cbp[y]["emp"])] for y in yrs if cbp[y]["pay"] and cbp[y]["emp"]], SRCC)]
    for k in list(c):
        c[k] = [s for s in c[k] if s["points"]]
        for s in c[k]:
            s["points"] = [[int(y), round(v, 2)] for y, v in s["points"] if v is not None]
        if not c[k]:
            del c[k]
    return c


def build():
    geo = json.load(open(os.path.join(CO, "tn_counties.geojson")))
    names = {f["properties"]["GEOID"]: f["properties"]["NAME"] for f in geo["features"]}
    est, cen = county_pop()
    cbp = county_cbp()
    counties = {}
    for g in sorted(names):
        counties[g] = {"name": names[g], "charts": charts_for(g, est.get(g, {}), cen.get(g, {}), cbp.get(g, {}))}
    state5 = charts_for("tn")
    # trim geometry precision for size
    for f in geo["features"]:
        def rnd(c):
            return [rnd(x) for x in c] if isinstance(c[0], list) else [round(c[0], 3), round(c[1], 3)]
        f["geometry"]["coordinates"] = rnd(f["geometry"]["coordinates"])
        f["properties"] = {"GEOID": f["properties"]["GEOID"], "NAME": f["properties"]["NAME"]}
    return counties, state5, geo


if __name__ == "__main__":
    counties, state5, geo = build()
    state = B.build()
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    json.dump({"counties": counties, "state5": state5}, open(os.path.join(ROOT, "data", "tn_counties.json"), "w"))
    with open(os.path.join(ROOT, "data", "tn_counties_long.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["geoid", "county", "chart", "series", "year", "value", "source"])
        for g, c in counties.items():
            for cid, ss in c["charts"].items():
                for s in ss:
                    for y, v in s["points"]:
                        w.writerow([g, c["name"], cid, s["name"], y, v, s["source"]])
    bundle = {"state": state, "counties": counties, "state5": state5, "geo": geo}
    with open(os.path.join(ROOT, "data.js"), "w", encoding="utf-8") as f:
        f.write("window.TN_DATA = " + json.dumps(bundle, separators=(",", ":")) + ";\n")
    # coverage report
    sample = counties["47157"]  # Shelby
    print("Shelby charts:", {k: [f"{s['name']}:{len(s['points'])}" for s in v] for k, v in sample["charts"].items()})
    small = counties["47175"]  # Van Buren (smallest)
    print("Van Buren charts:", sorted(small["charts"]))
    print("state5:", sorted(state5))
    print("data.js MB:", round(os.path.getsize(os.path.join(ROOT, "data.js")) / 1e6, 2))
