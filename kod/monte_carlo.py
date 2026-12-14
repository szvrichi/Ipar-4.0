"""Monte Carlo-kiértékelés: a két stratégia energia–komfort átváltása sok véletlen héten.

Egy futás W véletlen hetet (időjárás, jelenlét, zónaparaméterek) fűz össze, hetenként 4 zónával,
és minden paraméterbeállítást ugyanezeken a heteken értékel ki (páros összehasonlítás).

  python monte_carlo.py --mag 2026 --hetek 40          # paraméterrács mindkét stratégiára
  python monte_carlo.py --mag 2026 --halozat           # hálózati érzékenység (késleltetés, vesztés, kiesés)
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from klima import kornyezet, mutatok
from klima.futtato import futtat
from klima.halozat import HalozatiHibak

RACS = (
    [("A", {"alapjel": sp, "fokozat": fo, "hiszterezis": 0.6}) for sp in (20.5, 21.0, 21.5, 22.0, 22.5) for fo in (1, 2, 3)]
    + [("A", {"alapjel": 21.5, "fokozat": 2, "hiszterezis": h}) for h in (0.2, 0.4, 1.0, 1.5)]
    + [("B", {"alapjel": sp, "co2_kuszob": c, "keszenlet": 20.0}) for sp in (20.5, 21.0, 21.5, 22.0, 22.5)
       for c in (700, 800, 900, 1000)]
    # az első iteráció (19 °C-os készenlét) – a finomítás hatásának kimutatásához
    + [("B", {"alapjel": sp, "co2_kuszob": 800, "keszenlet": 19.0}) for sp in (21.0, 21.5, 22.0)]
)
ALAP = {"A": {"alapjel": 21.5, "fokozat": 2, "hiszterezis": 0.6}, "B": {"alapjel": 21.5, "co2_kuszob": 800.0, "keszenlet": 20.0}}


def forgatokonyv(mag: int, hetek: int):
    return kornyezet.osszefuz([kornyezet.letrehoz(mag * 1000 + i) for i in range(hetek)])


def egy_futas(fk, strategia, param, hibak=None):
    nap, _, esemenyek = futtat(fk, strategia, param, hibak=hibak, uzenet_szimulacio=False)
    zm = mutatok.zonamutatok(nap)
    o = mutatok.osszesit(zm)
    o.update({"strategia": strategia, **{f"p_{k}": v for k, v in param.items()},
              "watchdog_esemeny": sum(1 for e in esemenyek if e[2] == "WATCHDOG_TARTALEK")})
    return o, zm


def racs_futtatas(mag, hetek, ki: Path):
    fk = forgatokonyv(mag, hetek)
    sorok, zonas = [], []
    for s, p in RACS:
        t0 = time.perf_counter()
        o, zm = egy_futas(fk, s, p)
        sorok.append(o)
        zonas.append(pd.DataFrame({"strategia": s, **{f"p_{k}": v for k, v in p.items()}, "zona": fk.zonak.nevek,
                                   **{k: np.asarray(v, float) for k, v in zm.items()}}))
        print(f"{s} {p}  fűtés={o['futes_kwh']:6.1f} kWh  hőm.={o['homerseklet_szemelyora']:5.2f} szó  "
              f"CO2={o['co2_szemelyora']:5.2f} szó  szelepkapcs.={o['szelep_kapcsolas']:5.0f}  ({time.perf_counter() - t0:.0f} s)")
    pd.DataFrame(sorok).to_json(ki / f"mc_racs_{mag}.json", orient="records", indent=1, force_ascii=False)
    pd.concat(zonas).to_csv(ki / f"mc_zonak_{mag}.csv", index=False)


def halozat_futtatas(mag, hetek, ki: Path):
    fk = forgatokonyv(mag, hetek)
    sz = 1440
    kieses_kezd = 3 * sz + 5 * 60      # szerda 05:00 – a reggeli felfűtés közepe
    esetek = [("kesleltetes", d, HalozatiHibak(kesleltetes_lepes=d, watchdog_lepes=max(10, d + 5)))
              for d in (0, 2, 5, 10, 20, 30, 60)]
    esetek += [("parancs_vesztes", p, HalozatiHibak(parancs_vesztes=p)) for p in (0.1, 0.3, 0.5, 0.8, 0.95)]
    esetek += [("meres_vesztes", p, HalozatiHibak(meres_vesztes=p)) for p in (0.1, 0.3, 0.5, 0.8)]
    for perc in (30, 120, 360):
        esetek.append(("kieses_watchdoggal", perc, HalozatiHibak(kiesesek=[(kieses_kezd, kieses_kezd + perc)], watchdog_lepes=10)))
        esetek.append(("kieses_fix_tartalek", perc, HalozatiHibak(kiesesek=[(kieses_kezd, kieses_kezd + perc)], watchdog_lepes=10,
                                                                  tartalek_mod="fix")))
        esetek.append(("kieses_watchdog_nelkul", perc, HalozatiHibak(kiesesek=[(kieses_kezd, kieses_kezd + perc)],
                                                                     watchdog_lepes=10**9)))
    sorok = []
    for s in ("A", "B"):
        for tipus, ertek, h in esetek:
            t0 = time.perf_counter()
            o, _ = egy_futas(fk, s, ALAP[s], h)
            o.update({"hiba": tipus, "ertek": ertek})
            sorok.append(o)
            print(f"{s} {tipus}={ertek}: fűtés={o['futes_kwh']:6.1f}  hideg={o['hideg_perc']:6.1f} perc  "
                  f"CO2={o['co2_perc']:6.1f} perc  szelepút={o['szelep_ut_szazalek']:7.0f}  ({time.perf_counter() - t0:.0f} s)")
    pd.DataFrame(sorok).to_json(ki / f"mc_halozat_{mag}.json", orient="records", indent=1, force_ascii=False)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mag", type=int, default=2026)
    ap.add_argument("--hetek", type=int, default=40)
    ap.add_argument("--halozat", action="store_true")
    ap.add_argument("--kimenet", default="eredmenyek")
    a = ap.parse_args()
    ki = Path(a.kimenet)
    ki.mkdir(exist_ok=True)
    if a.halozat:
        halozat_futtatas(a.mag, a.hetek, ki)
    else:
        racs_futtatas(a.mag, a.hetek, ki)
    (ki / f"mc_meta_{a.mag}{'_halozat' if a.halozat else ''}.json").write_text(
        json.dumps({"mag": a.mag, "hetek": a.hetek, "zonak": 4 * a.hetek}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
