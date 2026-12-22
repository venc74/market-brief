# Ж (22.12.2026): еднократна проверка назад — данните. H.15 (federalreserve.gov, пакетът на релийза): RIFSPFF_N.B (EFFR от 1954), RIFLGFCY02_N.B (2Y от 1976);
# NY Fed: таргетът (от 07.2000); Yahoo: BTC-USD, ^GSPC, ^IXIC. Нищо не отива в брифа.
import sys, json, time, io, zipfile, urllib.request, xml.etree.ElementTree as ET, pathlib, datetime as dt
Z = pathlib.Path(sys.argv[1]); D = Z / "data"; D.mkdir(parents=True, exist_ok=True)
# пакетът на H.15 (zip, ~4 MB) — в нова празна папка; FRED (fredgraph.csv) от компютъра не отговаря (22.12.2026) — затова оригиналният източник
H = Z / "h15"
if not (H / "H15_data.xml").exists():
    H.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request("https://www.federalreserve.gov/datadownload/Output.aspx?rel=H15&filetype=zip", headers={"User-Agent": "Mozilla/5.0"})
    zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(req, timeout=180).read())).extract("H15_data.xml", H)
want = {"RIFSPFF_N.B": "effr", "RIFLGFCY02_N.B": "dgs2"}
out = {v: [] for v in want.values()}
cur = None
for ev, el in ET.iterparse(Z / "h15" / "H15_data.xml", events=("start", "end")):
    tag = el.tag.split("}")[-1]
    if ev == "start" and tag == "Series":
        cur = want.get(el.get("SERIES_NAME"))
    elif ev == "end" and tag == "Obs" and cur:
        v = el.get("OBS_VALUE")
        try:
            out[cur].append((el.get("TIME_PERIOD"), float(v)))
        except (TypeError, ValueError):
            pass
    elif ev == "end" and tag == "Series":
        cur = None; el.clear()
for k, rows in out.items():
    (D / f"{k}.csv").write_text("date,value\n" + "\n".join(f"{d},{v}" for d, v in rows if v > -900) + "\n")
    print(k, len(rows), rows[0], rows[-1])
tg = {}
for y in range(2000, 2027):
    url = f"https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate={y}-01-01&endDate={y}-12-31"
    for k in range(3):
        try:
            js = json.loads(urllib.request.urlopen(url, timeout=90).read())
            for r in js.get("refRates", []):
                tg[r["effectiveDate"]] = (r.get("targetRateFrom"), r.get("targetRateTo"))
            break
        except Exception as e:
            print("nyfed", y, k, type(e).__name__); time.sleep(3)
(D / "target.csv").write_text("date,from,to\n" + "\n".join(f"{d},{a},{b if b is not None else ''}" for d, (a, b) in sorted(tg.items())) + "\n")
print("target", len(tg), min(tg), max(tg))
import yfinance as yf
for s in ("BTC-USD", "^GSPC", "^IXIC"):
    h = yf.Ticker(s).history(period="max", interval="1d", auto_adjust=False)
    h.index = h.index.tz_localize(None) if getattr(h.index, "tz", None) else h.index
    h[["Close", "High", "Low"]].to_csv(D / f"{s.replace('^', '')}.csv")
    print(s, len(h), h.index[0].date(), h.index[-1].date())
