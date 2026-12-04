"""Parse every downloaded Census file into data/tn_census.json (used by index.html)
and data/tn_census_long.csv (one row per series/year)."""
import csv, io, json, os, re, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xlsx  # noqa: E402

RAW, HIST, CBPD = (os.path.join(ROOT, "raw", d) for d in ("acs", "hist", "cbp"))
ACS_YEARS = [y for y in range(2010, 2026) if y != 2020]
DEC_YEARS = [2000, 2010, 2020]

SRC = {
    "acs": "American Community Survey 1-Year Estimates (data.census.gov)",
    "dec": "Decennial Census 2000 SF1 / 2010 SF1 / 2020 DHC (data.census.gov)",
    "pep": "Population Estimates Program: intercensal & vintage 2025 estimates",
    "hu": "Population Estimates Program: housing unit estimates",
    "cps_inc": "CPS ASEC Historical Income Table H-8",
    "cps_pov": "CPS ASEC Historical Poverty Table 19",
    "coh": "Decennial Census, Historical Census of Housing Tables",
    "dinc": "Decennial Census, Historical Income Tables S1-S3",
    "edu": "Census 2000 PHC-T-41, A Half-Century of Learning",
    "cbp": "County Business Patterns (www2.census.gov files & data.census.gov)",
}


# ---------------------------------------------------------------- helpers
def norm(label):
    s = label.lower().replace("estimate!!", "").replace(":", "").strip()
    s = re.sub(r"^\s*!!", "", s)
    return re.sub(r"\s+", " ", s)


class Table:
    def __init__(self, kind, year, table, geo):
        p = os.path.join(RAW, f"{kind}{year}_{table}_{geo}.json")
        m = os.path.join(RAW, f"meta_{kind}{year}_{table}.json")
        self.ok = False
        if not os.path.exists(p):
            return
        d = json.load(open(p))
        if not d:
            return
        hdr, row = d["response"]["data"][0], d["response"]["data"][1]
        self.v = {}
        for k, x in zip(hdr, row):
            try:
                self.v[k] = float(x)
            except (TypeError, ValueError):
                pass
        meta = json.load(open(m))["variables"] if os.path.exists(m) and json.load(open(m)) else {}
        self.labels = {k: norm(v["label"]) for k, v in meta.items()
                       if k in self.v and re.search(r"(\d+E|\d+N|\d{3,})$", k)}
        self.ok = True

    def code(self, c):
        x = self.v.get(c)
        return None if x is None or x < -1e8 else x

    def lab(self, pattern):
        """Sum of values whose normalised label fully matches a regex."""
        hits = [self.v[k] for k, l in self.labels.items() if re.fullmatch(pattern, l)]
        return sum(hits) if hits else None


def T(kind, year, table, geo):
    t = Table(kind, year, table, geo)
    return t if t.ok else None


def ratio(a, b, scale=100):
    return None if a is None or not b else round(a / b * scale, 2)


def series_acs(fn, geo):
    out = []
    for y in ACS_YEARS:
        try:
            v = fn(y, geo)
        except Exception:
            v = None
        if v is not None:
            out.append([y, round(v, 2)])
    return out


def acs(table, fn):
    """fn(Table) -> value; returns (tn_points, us_points)."""
    def f(y, g):
        t = T("acs", y, table, g)
        return fn(t) if t else None
    return series_acs(f, "tn"), series_acs(f, "us")


def num(s):
    s = str(s).replace(",", "").replace("$", "").replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def S(name, pts, src, geo="tn", style="line"):
    return {"name": name, "geo": geo, "source": SRC[src], "style": style,
            "points": [[int(y), v] for y, v in pts if v is not None]}


def chart(cid, title, unit, series, note=None, kind="line"):
    return {"id": cid, "title": title, "unit": unit, "kind": kind,
            "series": [s for s in series if s["points"]], "note": note}


# ---------------------------------------------------------------- historical files
def text_row(fname, key, years, startcol=1):
    for line in open(os.path.join(HIST, fname), encoding="latin1"):
        if re.match(rf"\s*{key}\b", line):
            toks = re.split(r"\s{2,}|\t", line.strip())
            vals = [num(t) for t in toks[startcol:]]
            vals = [v for v in vals if v is not None or True][: len(years)]
            return {y: v for y, v in zip(years, vals)}
    return {}


def popest():
    tn, census = {}, {}
    # 1970s and 1980s: fixed-width blocks
    for f in ("st7080ts.txt", "st8090ts.txt"):
        lines = open(os.path.join(HIST, f), encoding="latin1").read().splitlines()
        hdr = None
        for l in lines:
            if re.search(r"(?<![\d/])\d{1,2}/\d{2}(?!\d)|\d/\d+cen", l):
                hdr = re.findall(r"(\d+)/(?:\d+/)?(\d{2})", l)
            m = re.match(r"\s*(?:47\s+)?TN\s+([\d\s]+)$", l)
            if m and hdr:
                for (mo, yy), v in zip(hdr, m.group(1).split()):
                    yr = 1900 + int(yy)
                    if mo == "4":
                        census[yr] = float(v)
                    else:
                        tn[yr] = float(v)
    # 1990s: row "1 47 Tennessee": 7/1/1999 ... 7/1/1990, 4/1/1990 base
    for l in open(os.path.join(HIST, "st-99-07.txt"), encoding="latin1"):
        if re.match(r"\s*1\s+47\s+Tennessee", l):
            vals = [float(x) for x in re.findall(r"\d{6,}", l)]
            for i, v in enumerate(vals[:10]):
                tn[1999 - i] = v
            break
    for f, base, cens in (("st-est00int-alldata.csv", "POPESTIMATE", "CENSUS2010POP"),
                          ("nst-est2020-alldata.csv", "POPESTIMATE", None),
                          ("NST-EST2025-ALLDATA.csv", "POPESTIMATE", None)):
        for r in csv.DictReader(open(os.path.join(HIST, f), encoding="latin1")):
            if r.get("NAME") == "Tennessee" and r.get("SEX", "0") == "0" and r.get("ORIGIN", "0") == "0" \
                    and r.get("RACE", "0") == "0" and r.get("AGEGRP", "0") == "0":
                for k, v in r.items():
                    m = re.fullmatch(base + r"(\d{4})", k)
                    if m:
                        y = int(m.group(1))
                        if f.startswith("st-est00") and y == 2010:
                            continue  # use later vintage for 2010+
                        if f.startswith("nst-est2020") and y == 2020:
                            continue
                        tn[y] = float(v)
                break
    return dict(sorted(tn.items())), census


def housing_estimates():
    hu = {}
    for l in open(os.path.join(HIST, "st-98-52.txt"), encoding="latin1"):
        if l.startswith("Tennessee"):
            vals = [float(x) for x in l.split()[1:]]
            hu[1980] = vals[0]
            for i, y in enumerate(range(1981, 1990)):
                hu[y] = vals[1 + i]
            hu[1990] = vals[10]
    for r in csv.DictReader(open(os.path.join(HIST, "hu-est00int-tot.csv"), encoding="latin1")):
        if r["STATE"] == "47" and r["COUNTY"] in ("", "0", "000"):
            for y in range(2000, 2010):
                hu[y] = float(r[f"HUEST_{y}"])
    for r in csv.DictReader(open(os.path.join(HIST, "HU-EST2020_ALL.csv"), encoding="latin1")):
        if r["STATE"] == "47" and r["COUNTY"] == "000":
            for y in range(2010, 2020):
                hu[y] = float(r[f"HUESTIMATE{y}"])
    rows = xlsx.read(os.path.join(HIST, "NST-EST2025-HU.xlsx"))
    rows = next(iter(rows.values()))
    yrs = rows[3]
    for r in rows:
        if r and r[0].strip(".") == "Tennessee":
            for i, y in enumerate(yrs):
                if y.isdigit():
                    hu[int(y)] = float(r[i])
    return dict(sorted(hu.items()))


def households_1980s():
    for l in open(os.path.join(HIST, "st-98-53.txt"), encoding="latin1"):
        if l.startswith("Tennessee"):
            v = [float(x) for x in l.split()[1:]]
            return {**{1980: v[0], 1990: v[10]}, **{1981 + i: v[1 + i] for i in range(9)}}
    return {}


def coh(fname, years=(2000, 1990, 1980, 1970)):
    out = {}
    for l in open(os.path.join(HIST, fname), encoding="latin1"):
        for key, geo in (("Tennessee", "tn"), ("United States", "us")):
            if l.startswith(key):
                toks = re.findall(r"\$?[\d,]+\.?\d*%?|NA", l[len(key):])
                out[geo] = {y: num(t) for y, t in zip(years, toks)}
    return out


def coh_units():
    """Share of housing units by structure type, 1970-2000."""
    out = {}
    for y in (1970, 1980, 1990, 2000):
        for l in open(os.path.join(HIST, f"units{y}.txt"), encoding="latin1"):
            if re.match(r"(TN|Tennessee)\s", l):
                pcts = [float(p) for p in re.findall(r"([\d.]+)%", l)]
                labels = ["1, detached", "1, attached", "2 to 4", "5 or more", "Mobile home", "Other"]
                out[y] = dict(zip(labels, pcts))
    return out


def dec_income(fname):
    out = {}
    for r in csv.reader(open(os.path.join(HIST, fname), encoding="latin1")):
        if r and r[0].strip(". ") in ("Tennessee", "United States"):
            geo = "tn" if "Tennessee" in r[0] else "us"
            vals = [num(x) for x in r[1:]]
            # columns: 1999, then (current, 1999$) pairs for 1989, 1979, 1969, 1959
            d = {1999: vals[0]}
            for i, y in enumerate((1989, 1979, 1969, 1959)):
                if 1 + 2 * i < len(vals) and vals[1 + 2 * i] is not None:
                    d[y] = vals[1 + 2 * i]
            out[geo] = d
    return out


def edu(fname):
    out = {}
    for r in csv.reader(open(os.path.join(HIST, fname), encoding="latin1")):
        if r and r[0].strip(". ") in ("Tennessee", "United States") and "tn" not in out or \
                (r and r[0].strip(". ") == "United States" and "us" not in out):
            geo = "tn" if "Tennessee" in r[0] else "us"
            if geo in out:
                continue
            vals = [num(x) for x in r[1:8]]
            out[geo] = dict(zip((1940, 1950, 1960, 1970, 1980, 1990, 2000), vals))
    return out


def cps_income():
    rows = xlsx.read(os.path.join(HIST, "h08.xlsx"))["h08"]
    blocks, cur = {}, None
    hdr = None
    for r in rows:
        if r and r[0] in ("Current Dollars",) or (r and r[0].startswith("2025 Dollars")):
            cur = "current" if r[0].startswith("Current") else "real"
        if r and r[0] == "State":
            hdr = r
        if r and r[0] in ("Tennessee", "United States") and hdr:
            d = {}
            for i in range(1, len(r), 2):
                y = re.match(r"\d{4}", hdr[i] or "")
                if y and num(r[i]) is not None and int(y.group()) not in d:
                    d[int(y.group())] = num(r[i])  # first occurrence (2013/2017 have two)
            blocks[(cur, "tn" if r[0] == "Tennessee" else "us")] = d
    return blocks


def cps_poverty():
    rows = xlsx.read(os.path.join(HIST, "hstpov19.xlsx"))["pov19"]
    out = {"tn": {}, "us": {}}
    year = None
    for r in rows:
        if r and re.fullmatch(r"\d{4}( \(\d+\))?", r[0].strip()):
            y = int(r[0][:4])
            year = y if y not in out["tn"] else None  # keep first of duplicate years
        if r and year and r[0] in ("Tennessee", "United States") and len(r) > 4:
            out["tn" if r[0] == "Tennessee" else "us"][year] = num(r[4])
    return out


def cbp_files():
    out = {}
    for y in range(1986, 2012):
        z = zipfile.ZipFile(os.path.join(CBPD, f"cbp{str(y)[2:]}st.zip"))
        txt = z.read(z.namelist()[0]).decode("latin1")
        for r in csv.DictReader(io.StringIO(txt)):
            ind = r.get("sic") or r.get("naics")
            if r["fipstate"] == "47" and set(ind) <= {"-"} and r.get("lfo", "-") == "-":
                out[y] = {"est": float(r["est"]), "emp": float(r["emp"]), "pay": float(r["ap"])}
                break
    for y in range(2012, 2024):
        p = os.path.join(RAW, f"cbp{y}_tn.json")
        d = json.load(open(p))["response"]["data"]
        h = d[0]
        for row in d[1:]:
            r = dict(zip(h, row))
            naics = next(v for k, v in r.items() if re.fullmatch(r"NAICS\d{4}", k))
            if naics == "00" and r["LFO"] == "001" and r["EMPSZES"] == "001":
                out[y] = {"est": float(r["ESTAB"]), "emp": float(r["EMP"]), "pay": float(r["PAYANN"])}
                break
    return out


def intercensal_race():
    """2000-2009 race/Hispanic shares from intercensal estimates (non-Hispanic race alone)."""
    rows = [r for r in csv.DictReader(open(os.path.join(HIST, "st-est00int-sexracehisp.csv"), encoding="latin1"))
            if r["NAME"] == "Tennessee" and r["SEX"] == "0"]
    get = lambda o, rc, y: float(next(r for r in rows if r["ORIGIN"] == o and r["RACE"] == rc)[f"POPESTIMATE{y}"])
    out = {}
    for y in range(2000, 2010):
        tot = get("0", "0", y)
        out[y] = {"Hispanic or Latino": get("2", "0", y) / tot * 100,
                  "White alone, not Hispanic": get("1", "1", y) / tot * 100,
                  "Black alone, not Hispanic": get("1", "2", y) / tot * 100,
                  "Asian alone, not Hispanic": get("1", "4", y) / tot * 100,
                  "Two or more races, not Hispanic": get("1", "6", y) / tot * 100,
                  "_hisp_count": get("2", "0", y)}
    return out


# ---------------------------------------------------------------- decennial helpers
DEC_T = {
    "pop": {2000: "P001", 2010: "P1", 2020: "P1"},
    "age": {2000: "P013", 2010: "P13", 2020: "P13"},
    "hu": {2000: "H001", 2010: "H1", 2020: "H1"},
    "occ": {2000: "H003", 2010: "H3", 2020: "H3"},
    "ten": {2000: "H004", 2010: "H4", 2020: "H4"},
    "hh": {2000: "P015", 2010: "P18", 2020: "P16"},
    "hhs": {2000: "P017", 2010: "P17", 2020: "P17"},
    "race": {2000: "P004", 2010: "P5", 2020: "P5"},
    "sexage": {2000: "P012", 2010: "P12", 2020: "P12"},
}


def dec(key, fn, geo="tn"):
    pts = []
    for y in DEC_YEARS:
        t = T("dec", y, DEC_T[key][y], geo)
        if t:
            try:
                v = fn(t, y)
            except Exception:
                v = None
            if v is not None:
                pts.append([y, round(v, 2)])
    return pts


def first(t, *_):
    keys = sorted(t.labels)
    return t.v[keys[0]] if keys else None


def by_label(pattern):
    return lambda t, *_: t.lab(pattern)


def dec_share(pattern):
    return lambda t, *_: ratio(t.lab(pattern), t.lab("total"))


def age_share(t, y, lo, hi):
    """Share of total population in age band [lo, hi] from the sex-by-age table."""
    tot = t.lab("total")
    s = 0
    for k, l in t.labels.items():
        m = re.fullmatch(r"total!!(male|female)!!(.+)", l)
        if not m:
            continue
        a = m.group(2)
        nums = [int(x) for x in re.findall(r"\d+", a)]
        if "under" in a:
            a0, a1 = 0, nums[0] - 1
        elif "and over" in a:
            a0, a1 = nums[0], 200
        elif len(nums) == 2:
            a0, a1 = nums
        elif len(nums) == 1:
            a0 = a1 = nums[0]
        else:
            continue
        if a0 >= lo and a1 <= hi:
            s += t.v[k]
    return ratio(s, tot)


# ---------------------------------------------------------------- build
def build():
    pop, census = popest()
    hu = housing_estimates()
    hh80 = households_1980s()
    owner, values, rents, alone = coh("owner-tab.txt"), coh("values-unadj.txt"), coh("grossrents-unadj.txt"), coh("livealone-rates.txt")
    units = coh_units()
    hinc, finc, pinc = dec_income("income_state1.csv"), dec_income("income_state2.csv"), dec_income("income_state3.csv")
    hs, ba = edu("edu_table5a.csv"), edu("edu_table6a.csv")
    cpsi, cpsp = cps_income(), cps_poverty()
    cbp = cbp_files()
    irace = intercensal_race()

    for y in DEC_YEARS:  # decennial counts from data.census.gov
        t = T("dec", y, DEC_T["pop"][y], "tn")
        census[y] = t.lab("total")
    census = dict(sorted(census.items()))

    U = lambda d: sorted(d.items())
    sections = []

    # -- Populations and People
    tn_u18 = acs("B01001", lambda t: (sum(t.code(f"B01001_{i:03d}E") for i in [3, 4, 5, 6, 27, 28, 29, 30])) / t.code("B01001_001E") * 100)
    tn_65 = acs("B01001", lambda t: (sum(t.code(f"B01001_{i:03d}E") for i in [20, 21, 22, 23, 24, 25, 44, 45, 46, 47, 48, 49])) / t.code("B01001_001E") * 100)
    chg = [[y, pop[y] - pop[y - 1]] for y in pop if y - 1 in pop]
    medage = acs("B01002", lambda t: t.code("B01002_001E"))
    fb = acs("B05002", lambda t: ratio(t.lab("total!!foreign[- ]born"), t.lab("total")))
    lang = acs("C16001", lambda t: 100 - ratio(t.lab(r"total!!(speak only english|english only)"), t.lab("total")))
    mob = acs("B07003", lambda t: 100 - ratio(t.lab("total!!same house 1 year ago"), t.lab("total")))
    vet = acs("B21001", lambda t: ratio(t.lab("total!!veteran"), t.lab("total")))
    sections.append({"id": "populations-and-people", "title": "Populations and People", "icon": "people",
        "headline": {"label": "Total Population", "chart": "pop", "series": 0},
        "charts": [
            chart("pop", "Total Population, 1970–2025", "count", [
                S("Annual estimate (July 1)", U(pop), "pep"),
                S("Decennial census count (April 1)", U(census), "dec", style="dot")],
                "1970–2000 counts from census.gov historical tables; estimates are intercensal (1970–2010) and Vintage 2020/2025."),
            chart("popchg", "Annual Population Change", "count", [S("Change from prior year", chg, "pep")], kind="bar"),
            chart("medage", "Median Age", "years", [
                S("Tennessee (ACS)", medage[0], "acs"), S("United States (ACS)", medage[1], "acs", "us"),
                S("Tennessee (Census)", dec("age", lambda t, y: first(t)), "dec", style="dot"),
                S("United States (Census)", dec("age", lambda t, y: first(t), "us"), "dec", "us", style="dot")]),
            chart("agegroups", "Children and Older Adults (% of Population)", "pct", [
                S("Under 18 (ACS)", tn_u18[0], "acs"), S("65 and over (ACS)", tn_65[0], "acs"),
                S("Under 18 (Census)", dec("sexage", lambda t, y: age_share(t, y, 0, 17)), "dec", style="dot"),
                S("65 and over (Census)", dec("sexage", lambda t, y: age_share(t, y, 65, 200)), "dec", style="dot")],
                "Tennessee only.", kind="multi"),
            chart("foreign", "Foreign-Born Population (%)", "pct", [S("Tennessee", fb[0], "acs"), S("United States", fb[1], "acs", "us")]),
            chart("lang", "Language Other Than English Spoken at Home (%)", "pct", [S("Tennessee", lang[0], "acs"), S("United States", lang[1], "acs", "us")], "Population 5 years and over."),
            chart("mobility", "Moved in the Last Year (%)", "pct", [S("Tennessee", mob[0], "acs"), S("United States", mob[1], "acs", "us")], "Population 1 year and over living in a different house one year earlier."),
            chart("veterans", "Veterans (% of Civilian Adults)", "pct", [S("Tennessee", vet[0], "acs"), S("United States", vet[1], "acs", "us")]),
        ]})

    # -- Income and Poverty
    mhi = acs("B19013", lambda t: t.code("B19013_001E"))
    mfi = acs("B19113", lambda t: t.code("B19113_001E"))
    pci = acs("B19301", lambda t: t.code("B19301_001E"))
    pov = acs("B17001", lambda t: ratio(t.lab("total!!income in the past 12 months below poverty level"), t.lab("total")))
    sections.append({"id": "income-and-poverty", "title": "Income and Poverty", "icon": "income",
        "headline": {"label": "Median Household Income", "chart": "mhi", "series": 0},
        "charts": [
            chart("mhi", "Median Household Income (current dollars)", "usd", [
                S("Tennessee (ACS)", mhi[0], "acs"), S("United States (ACS)", mhi[1], "acs", "us"),
                S("Tennessee (CPS)", U(cpsi.get(("current", "tn"), {})), "cps_inc"),
                S("Tennessee (Census)", U(hinc.get("tn", {})), "dinc", style="dot"),
                S("United States (Census)", U(hinc.get("us", {})), "dinc", "us", style="dot")],
                "Census values are prior-year incomes (e.g., the 1980 census reports 1979 income) and are plotted at the income year. CPS state estimates have large margins of error."),
            chart("mhireal", "Median Household Income, Inflation-Adjusted (2025 dollars)", "usd", [
                S("Tennessee (CPS)", U(cpsi.get(("real", "tn"), {})), "cps_inc"),
                S("United States (CPS)", U(cpsi.get(("real", "us"), {})), "cps_inc", "us")]),
            chart("mfi", "Median Family Income (current dollars)", "usd", [
                S("Tennessee (ACS)", mfi[0], "acs"), S("United States (ACS)", mfi[1], "acs", "us"),
                S("Tennessee (Census)", U(finc.get("tn", {})), "dinc", style="dot"),
                S("United States (Census)", U(finc.get("us", {})), "dinc", "us", style="dot")]),
            chart("pci", "Per Capita Income (current dollars)", "usd", [
                S("Tennessee (ACS)", pci[0], "acs"), S("United States (ACS)", pci[1], "acs", "us"),
                S("Tennessee (Census)", U(pinc.get("tn", {})), "dinc", style="dot"),
                S("United States (Census)", U(pinc.get("us", {})), "dinc", "us", style="dot")]),
            chart("pov", "Poverty Rate (%)", "pct", [
                S("Tennessee (ACS)", pov[0], "acs"), S("United States (ACS)", pov[1], "acs", "us"),
                S("Tennessee (CPS)", U(cpsp["tn"]), "cps_pov"), S("United States (CPS)", U(cpsp["us"]), "cps_pov", "us")],
                "CPS ASEC single-year state estimates (1980–2025) are noisy; ACS is the official source for state poverty."),
        ]})

    # -- Education
    ba_acs = acs("B15002", lambda t: ratio(t.lab(r"total!!(male|female)!!(bachelor|master|professional|doctorate).*"), t.lab("total")))
    hs_acs = acs("B15002", lambda t: ratio(t.lab(r"total!!(male|female)!!(high school graduate|some college|associate|bachelor|master|professional|doctorate).*"), t.lab("total")))
    sections.append({"id": "education", "title": "Education", "icon": "education",
        "headline": {"label": "Bachelor's Degree or Higher", "chart": "ba", "series": 0},
        "charts": [
            chart("ba", "Bachelor's Degree or Higher (% of Adults 25+)", "pct", [
                S("Tennessee (ACS)", ba_acs[0], "acs"), S("United States (ACS)", ba_acs[1], "acs", "us"),
                S("Tennessee (Census)", U(ba.get("tn", {})), "edu", style="dot"),
                S("United States (Census)", U(ba.get("us", {})), "edu", "us", style="dot")],
                "1940–1960 census values are 4+ years of college."),
            chart("hs", "High School Graduate or Higher (% of Adults 25+)", "pct", [
                S("Tennessee (ACS)", hs_acs[0], "acs"), S("United States (ACS)", hs_acs[1], "acs", "us"),
                S("Tennessee (Census)", U(hs.get("tn", {})), "edu", style="dot"),
                S("United States (Census)", U(hs.get("us", {})), "edu", "us", style="dot")]),
        ]})

    # -- Employment
    lf = r"total!!in labor force!!civilian labor force"
    emp = acs("B23025", lambda t: ratio(t.lab(lf + "!!employed"), t.lab("total")))
    unemp = acs("B23025", lambda t: ratio(t.lab(lf + "!!unemployed"), t.lab(lf)))
    wfh = acs("B08301", lambda t: ratio(t.lab(r"total!!worked (at|from) home"), t.lab("total")))

    def travel(y, g):
        a, b = T("acs", y, "B08013", g), T("acs", y, "B08301", g)
        if not a or not b:
            return None
        return a.code("B08013_001E") / (b.lab("total") - b.lab(r"total!!worked (at|from) home"))
    trav = (series_acs(travel, "tn"), series_acs(travel, "us"))
    cls = {}
    for name, pat in (("Private wage and salary", r"total!!(male|female)!!private (for-profit|not-for-profit) wage and salary workers"),
                      ("Government", r"total!!(male|female)!!(local|state|federal) government workers"),
                      ("Self-employed (not incorporated)", r"total!!(male|female)!!self-employed in own not incorporated business workers( and unpaid family workers)?")):
        cls[name] = acs("B24080", lambda t, p=pat: ratio(t.lab(p), t.lab("total")))[0]
    sections.append({"id": "employment", "title": "Employment", "icon": "employment",
        "headline": {"label": "Employment Rate", "chart": "emprate", "series": 0},
        "charts": [
            chart("emprate", "Employment Rate (% of Population 16+)", "pct", [S("Tennessee", emp[0], "acs"), S("United States", emp[1], "acs", "us")]),
            chart("unemp", "Unemployment Rate (%)", "pct", [S("Tennessee", unemp[0], "acs"), S("United States", unemp[1], "acs", "us")], "Share of the civilian labor force, ACS."),
            chart("commute", "Mean Travel Time to Work (minutes)", "min", [S("Tennessee", trav[0], "acs"), S("United States", trav[1], "acs", "us")]),
            chart("wfh", "Worked From Home (% of Workers)", "pct", [S("Tennessee", wfh[0], "acs"), S("United States", wfh[1], "acs", "us")]),
            chart("class", "Class of Worker (% of Civilian Employed 16+)", "pct", [S(k, v, "acs") for k, v in cls.items()], "Tennessee only.", kind="multi"),
        ]})

    # -- Housing
    hu_acs = acs("B25001", lambda t: t.code("B25001_001E"))
    own = acs("B25003", lambda t: ratio(t.lab("total!!owner occupied"), t.lab("total")))
    vac = acs("B25002", lambda t: ratio(t.lab("total!!vacant"), t.lab("total")))
    val = acs("B25077", lambda t: t.code("B25077_001E"))
    rent = acs("B25064", lambda t: t.code("B25064_001E"))
    hu_cens = {}
    for y in (1970, 1980, 1990):
        for l in open(os.path.join(HIST, f"units{y}.txt"), encoding="latin1"):
            if l.startswith("TN "):
                nums_ = [float(x) for x in re.findall(r"(?<![\d.])(\d{4,})(?=\s|$|\s*\d)", re.sub(r"[\d.]+%", " ", l))]
                hu_cens[y] = sum(nums_)
    for p in dec("hu", by_label("total")):
        hu_cens[p[0]] = p[1]
    struct = {k: [[y, units[y].get(k)] for y in sorted(units) if units[y].get(k) is not None]
              for k in ("1, detached", "5 or more", "Mobile home")}
    sections.append({"id": "housing", "title": "Housing", "icon": "housing",
        "headline": {"label": "Total Housing Units", "chart": "hu", "series": 0},
        "charts": [
            chart("hu", "Total Housing Units", "count", [
                S("Annual estimate (July 1)", U({y: v for y, v in hu.items() if y not in (1980, 1990)}), "hu"),
                S("Decennial census count", U(hu_cens), "coh", style="dot"),
                S("ACS 1-year estimate", hu_acs[0], "acs")],
                "No state housing-unit estimate series is published for 1991–1999."),
            chart("own", "Homeownership Rate (% of Occupied Units)", "pct", [
                S("Tennessee (ACS)", own[0], "acs"), S("United States (ACS)", own[1], "acs", "us"),
                S("Tennessee (Census)", U(owner["tn"]) + dec("ten", dec_share(r"total!!(owner occupied|owned .*)")), "coh", style="dot"),
                S("United States (Census)", U(owner["us"]) + dec("ten", dec_share(r"total!!(owner occupied|owned .*)"), "us"), "coh", "us", style="dot")]),
            chart("value", "Median Home Value (current dollars)", "usd", [
                S("Tennessee (ACS)", val[0], "acs"), S("United States (ACS)", val[1], "acs", "us"),
                S("Tennessee (Census)", U(values["tn"]), "coh", style="dot"), S("United States (Census)", U(values["us"]), "coh", "us", style="dot")],
                "Owner-occupied units."),
            chart("rent", "Median Gross Rent (current dollars)", "usd", [
                S("Tennessee (ACS)", rent[0], "acs"), S("United States (ACS)", rent[1], "acs", "us"),
                S("Tennessee (Census)", U(rents["tn"]), "coh", style="dot"), S("United States (Census)", U(rents["us"]), "coh", "us", style="dot")]),
            chart("vacancy", "Vacant Housing Units (%)", "pct", [
                S("Tennessee (ACS)", vac[0], "acs"), S("United States (ACS)", vac[1], "acs", "us"),
                S("Tennessee (Census)", dec("occ", dec_share("total!!vacant")), "dec", style="dot"),
                S("United States (Census)", dec("occ", dec_share("total!!vacant"), "us"), "dec", "us", style="dot")]),
            chart("structure", "Housing Units by Structure Type (%), 1970–2000", "pct",
                  [S(k if k != "1, detached" else "Single-family detached", v, "coh", style="dotline") for k, v in struct.items()],
                  "Tennessee, decennial census.", kind="multi"),
        ]})

    # -- Health
    unins = acs("B27001", lambda t: ratio(t.lab(r".*no health insurance coverage"), t.lab("total")))
    dis = acs("B18101", lambda t: ratio(t.lab(r".*with a disability"), t.lab("total")))
    sections.append({"id": "health", "title": "Health", "icon": "health",
        "headline": {"label": "Without Health Care Coverage", "chart": "unins", "series": 0},
        "charts": [
            chart("unins", "Without Health Care Coverage (%)", "pct", [S("Tennessee", unins[0], "acs"), S("United States", unins[1], "acs", "us")], "Civilian noninstitutionalized population."),
            chart("disab", "With a Disability (%)", "pct", [S("Tennessee", dis[0], "acs"), S("United States", dis[1], "acs", "us")], "Civilian noninstitutionalized population."),
        ]})

    # -- Business and Economy
    sections.append({"id": "business-and-economy", "title": "Business and Economy", "icon": "business",
        "headline": {"label": "Total Employer Establishments", "chart": "estab", "series": 0},
        "charts": [
            chart("estab", "Employer Establishments, 1986–2023", "count", [S("Tennessee", [[y, v["est"]] for y, v in sorted(cbp.items())], "cbp")],
                  "SIC-based through 1997, NAICS from 1998."),
            chart("cbpemp", "Paid Employees (mid-March)", "count", [S("Tennessee", [[y, v["emp"]] for y, v in sorted(cbp.items())], "cbp")]),
            chart("payroll", "Annual Payroll (current dollars)", "usd", [S("Tennessee", [[y, v["pay"] * 1000] for y, v in sorted(cbp.items())], "cbp")]),
            chart("avgpay", "Average Annual Pay per Employee (current dollars)", "usd", [S("Tennessee", [[y, round(v["pay"] * 1000 / v["emp"])] for y, v in sorted(cbp.items())], "cbp")]),
        ]})

    # -- Families and Living Arrangements
    hh = acs("B11001", lambda t: t.code("B11001_001E"))
    hhs = acs("B25010", lambda t: t.code("B25010_001E"))
    alone_acs = acs("B11001", lambda t: ratio(t.lab("total!!nonfamily households!!householder living alone"), t.lab("total")))
    married = acs("B11001", lambda t: ratio(t.lab(r"total!!family households!!married-couple (family|household)"), t.lab("total")))

    hhs_dec = dec("hhs", lambda t, y: first(t) if y != 2020 else None)
    hhs_dec_us = dec("hhs", lambda t, y: first(t) if y != 2020 else None, "us")
    for g, lst in (("tn", hhs_dec), ("us", hhs_dec_us)):
        a, b = T("dec", 2020, "P17", g), T("dec", 2020, "P16", g)
        if a and b:
            lst.append([2020, round(a.lab("total!!in households") / b.lab("total"), 2)])
    hh_dec = dec("hh", by_label("total"))
    sections.append({"id": "families-and-living-arrangements", "title": "Families and Living Arrangements", "icon": "family",
        "headline": {"label": "Total Households", "chart": "hh", "series": 0},
        "charts": [
            chart("hh", "Total Households", "count", [
                S("ACS 1-year estimate", hh[0], "acs"),
                S("Annual estimate, 1980s", U(hh80), "hu"),
                S("Decennial census count", hh_dec, "dec", style="dot")]),
            chart("hhsize", "Average Household Size", "num", [
                S("Tennessee (ACS)", hhs[0], "acs"), S("United States (ACS)", hhs[1], "acs", "us"),
                S("Tennessee (Census)", hhs_dec, "dec", style="dot"), S("United States (Census)", hhs_dec_us, "dec", "us", style="dot")]),
            chart("alone", "Living Alone (% of Households)", "pct", [
                S("Tennessee (ACS)", alone_acs[0], "acs"), S("United States (ACS)", alone_acs[1], "acs", "us"),
                S("Tennessee (Census)", U(alone["tn"]) + dec("hh", dec_share(r"total!!nonfamily households!!householder living alone")), "coh", style="dot"),
                S("United States (Census)", U(alone["us"]) + dec("hh", dec_share(r"total!!nonfamily households!!householder living alone"), "us"), "coh", "us", style="dot")]),
            chart("married", "Married-Couple Households (%)", "pct", [S("Tennessee", married[0], "acs"), S("United States", married[1], "acs", "us")]),
        ]})

    # -- Race and Ethnicity
    groups = [("Hispanic or Latino", r"total!!hispanic or latino"),
              ("White alone, not Hispanic", r"total!!not hispanic or latino!!(population of one race!!)?white alone"),
              ("Black alone, not Hispanic", r"total!!not hispanic or latino!!(population of one race!!)?black or african american alone"),
              ("Asian alone, not Hispanic", r"total!!not hispanic or latino!!(population of one race!!)?asian alone"),
              ("Two or more races, not Hispanic", r"total!!not hispanic or latino!!two or more races")]
    race_series = []
    for name, pat in groups:
        race_series.append(S(name + " (ACS)", acs("B03002", lambda t, p=pat: ratio(t.lab(p), t.lab("total")))[0], "acs") | {"group": name})
        race_series.append(S(name + " (Census)", dec("race", dec_share(pat)), "dec", style="dot") | {"group": name})
        race_series.append(S(name + " (Estimates)", [[y, round(irace[y][name], 2)] for y in irace], "pep", style="dash") | {"group": name})
    hisp_n = acs("B03002", lambda t: t.lab("total!!hispanic or latino"))
    sections.append({"id": "race-and-ethnicity", "title": "Race and Ethnicity", "icon": "race",
        "headline": {"label": "Hispanic or Latino (of any race)", "chart": "hisp", "series": 0},
        "charts": [
            chart("hisp", "Hispanic or Latino Population (of any race)", "count", [
                S("ACS 1-year estimate", hisp_n[0], "acs"),
                S("Intercensal estimate", [[y, irace[y]["_hisp_count"]] for y in irace], "pep", style="dash"),
                S("Decennial census count", dec("race", by_label("total!!hispanic or latino")), "dec", style="dot")]),
            chart("race", "Race and Hispanic Origin (% of Population)", "pct", race_series,
                  "Race 'alone' categories begin with the 2000 census. Solid = ACS, dashed = intercensal estimates, dots = census counts. 'Two or more races' rose sharply in 2020 partly because of changes to how race was coded.", kind="multi"),
        ]})

    meta = {"title": "Tennessee", "geo": "State in United States",
            "blurb": "Tennessee has a land area of 41,224.8 square miles and a water area of 905.1 square miles. It is the 34th largest state by area. Tennessee is bordered by Georgia, Virginia, Alabama, Arkansas, Mississippi, Kentucky, North Carolina, and Missouri.",
            "built": __import__("datetime").date.today().isoformat(),
            "sources": SRC}
    return {"meta": meta, "sections": sections}


if __name__ == "__main__":
    data = build()
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    json.dump(data, open(os.path.join(ROOT, "data", "tn_census.json"), "w"), indent=1)
    with open(os.path.join(ROOT, "data", "tn_census_long.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["section", "chart", "series", "geography", "year", "value", "source"])
        n = 0
        for s in data["sections"]:
            for c in s["charts"]:
                for se in c["series"]:
                    for y, v in se["points"]:
                        w.writerow([s["title"], c["title"], se["name"], "Tennessee" if se["geo"] == "tn" else "United States", y, v, se["source"]])
                        n += 1
    # report
    for s in data["sections"]:
        for c in s["charts"]:
            print(f"{c['id']:10s}", " | ".join(f"{se['name']}: {len(se['points'])} pts {se['points'][0][0]}-{se['points'][-1][0]} last={se['points'][-1][1]}" for se in c["series"]))
            missing = [se for se in c["series"] if not se["points"]]
    print("rows:", n)
