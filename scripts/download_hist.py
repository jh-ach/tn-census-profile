"""Download historical Census files (no API key needed) into raw/hist and raw/cbp."""
import urllib.request, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = "https://www2.census.gov/programs-surveys/"
FILES = {
 "st7080ts.txt": W+"popest/tables/1980-1990/state/asrh/st7080ts.txt",
 "st8090ts.txt": W+"popest/tables/1980-1990/state/asrh/st8090ts.txt",
 "st-99-07.txt": W+"popest/tables/1990-2000/state/totals/st-99-07.txt",
 "st-est00int-alldata.csv": W+"popest/datasets/2000-2010/intercensal/state/st-est00int-alldata.csv",
 "nst-est2020-alldata.csv": W+"popest/datasets/2010-2020/state/totals/nst-est2020-alldata.csv",
 "NST-EST2025-ALLDATA.csv": W+"popest/datasets/2020-2025/state/totals/NST-EST2025-ALLDATA.csv",
 "st_int_asrh.txt": W+"popest/datasets/1980-1990/state/asrh/st_int_asrh.txt",
 "st-est00int-sexracehisp.csv": W+"popest/datasets/2000-2010/intercensal/state/st-est00int-sexracehisp.csv",
 "hu-est00int-tot.csv": W+"popest/datasets/2000-2010/intercensal/housing/hu-est00int-tot.csv",
 "HU-EST2020_ALL.csv": W+"popest/datasets/2010-2020/housing/HU-EST2020_ALL.csv",
 "NST-EST2025-HU.xlsx": W+"popest/tables/2020-2025/housing/totals/NST-EST2025-HU.xlsx",
 "owner-tab.txt": W+"decennial/tables/time-series/coh-owner/owner-tab.txt",
 "values-unadj.txt": W+"decennial/tables/time-series/coh-values/values-unadj.txt",
 "grossrents-unadj.txt": W+"decennial/tables/time-series/coh-grossrents/grossrents-unadj.txt",
 "livealone-rates.txt": W+"decennial/tables/time-series/coh-livealone/livealone-rates.txt",
 "h08.xlsx": W+"cps/tables/time-series/historical-income-households/h08.xlsx",
 "hstpov21.xlsx": W+"cps/tables/time-series/historical-poverty-people/hstpov21.xlsx",
 "histtab3.xlsx": "https://www.census.gov/housing/hvs/data/histtab3.xlsx",
}
for y in range(1970, 2001, 10):
    FILES[f"units{y}.txt"] = W+f"decennial/tables/time-series/coh-units/units{y}.txt"
    FILES[f"movers{y}.txt"] = W+f"decennial/tables/time-series/coh-movers/movers{y}.txt"
for i in range(1, 5):
    FILES[f"income_state{i}.csv"] = W+f"decennial/tables/time-series/historical-income-states/state{i}.csv"
for t in ["table1","table2","table3","table4","table5a","table6a","table7a","table8a","table9a","table10a","table11a","table12a","table13a","table14a"]:
    FILES[f"edu_{t}.csv"] = W+f"demo/tables/educational-attainment/time-series/educational-attainment-1940-2000/{t}.csv"
for n in range(46, 54):
    FILES[f"st-98-{n}.txt"] = W+f"popest/tables/1990-2000/housing/totals/st-98-{n}.txt"
CBP = {f"cbp{str(y)[2:]}st.zip": W+f"cbp/datasets/{y}/cbp{str(y)[2:]}st.zip" for y in range(1986, 2012)}

def fetch(name, url, folder):
    path = os.path.join(ROOT, "raw", folder, name)
    if os.path.exists(path) and os.path.getsize(path) > 0: return
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=120).read()
            open(path, "wb").write(data); print("ok ", name, len(data)); return
        except Exception as e:
            err = e; time.sleep(2)
    print("FAIL", name, err)

for k, v in FILES.items(): fetch(k, v, "hist")
for k, v in CBP.items(): fetch(k, v, "cbp")
