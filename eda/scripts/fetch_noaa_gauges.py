"""Download NOAA 2022 Sea Level Rise Technical Report projections for the Alaska water-level
gauges from the NOAA CO-OPS Derived Product API (product slr_projections).

These are the gauge-point inputs behind the EPA layers (the paper TIN-interpolates the NOAA 2022
gauge and 1-degree-grid projections). Used to check the local rise recovered from the depth
layers (DATA_ISSUES.md #5, EDA.md section 3).

Writes <DATA>/raw/noaa_coops_slr_2022/{station}.json (raw, one file per gauge) and
<DATA>/raw/noaa_coops_slr_2022/stations_AK.json. Login node is fine (27 small requests).
"""

import json
import time
import urllib.error
import urllib.request

import slr

OUT = slr.RAW / "noaa_coops_slr_2022"
MDAPI = "https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations.json?type=waterlevels"
SLRAPI = ("https://api.tidesandcurrents.noaa.gov/dpapi/prod/webapi/product/slr_projections.json"
          "?station={sid}&units=metric")


def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    stations = [s for s in get(MDAPI)["stations"] if s.get("state") == "AK"]
    (OUT / "stations_AK.json").write_text(json.dumps(stations, indent=1))
    for s in stations:
        path = OUT / f"{s['id']}.json"
        if path.exists():
            continue
        try:
            d = get(SLRAPI.format(sid=s["id"]))
        except urllib.error.HTTPError as e:  # gauges without a 2022 projection return 400
            print(s["id"], s["name"], "no projection:", e.code, flush=True)
            continue
        path.write_text(json.dumps(d, indent=1))
        print(s["id"], s["name"], d.get("count"), flush=True)
        time.sleep(0.5)


if __name__ == "__main__":
    main()
