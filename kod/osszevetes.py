"""Páros összehasonlítás: a B és az A stratégia különbsége ugyanazokon a zónaheteken,
95%-os bootstrap-konfidenciaintervallummal (a zónák újramintavételezésével).

Bemenet:  eredmenyek/mc_zonak_<mag>.csv
Kimenet:  eredmenyek/paros_kulonbseg_<mag>.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

MUTATOK = ["futes_kwh", "ventilator_kwh", "homerseklet_szemelyora", "co2_szemelyora", "hideg_perc",
           "homerseklet_perc", "co2_perc", "szelep_kapcsolas", "fokozat_kapcsolas", "szelep_ut_szazalek"]


def valaszt(df, strategia, **p):
    x = df[df.strategia == strategia]
    for k, v in p.items():
        x = x[x[f"p_{k}"] == v]
    return x.set_index("zona")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mag", type=int, default=2026)
    ap.add_argument("--mappa", default="eredmenyek")
    a = ap.parse_args()
    df = pd.read_csv(Path(a.mappa) / f"mc_zonak_{a.mag}.csv")
    A = valaszt(df, "A", alapjel=21.5, fokozat=2, hiszterezis=0.6)
    parok = {"B (20 °C készenlét)": valaszt(df, "B", alapjel=21.5, co2_kuszob=800, keszenlet=20.0),
             "B (19 °C készenlét, 1. iteráció)": valaszt(df, "B", alapjel=21.5, co2_kuszob=800, keszenlet=19.0)}
    rng = np.random.default_rng(5)
    ki = {}
    for nev, B in parok.items():
        B = B.loc[A.index]
        n = len(A)
        idx = [rng.integers(0, n, n) for _ in range(2000)]
        sor = {}
        for m in MUTATOK:
            d = (B[m] - A[m]).to_numpy(float)
            bs = np.array([d[i].mean() for i in idx])
            alap = A[m].mean()
            sor[m] = {"A": float(alap), "B": float(B[m].mean()), "kulonbseg": float(d.mean()),
                      "ci": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                      "relativ": float(d.mean() / alap) if alap else None,
                      "B_jobb_zonak_aranya": float(np.mean(d < 0))}
        ki[nev] = sor
    (Path(a.mappa) / f"paros_kulonbseg_{a.mag}.json").write_text(json.dumps(ki, indent=2, ensure_ascii=False), encoding="utf-8")
    for nev, sor in ki.items():
        print(nev)
        for m, v in sor.items():
            print(f"  {m:24s} A={v['A']:9.2f}  B={v['B']:9.2f}  Δ={v['kulonbseg']:9.2f}  CI=[{v['ci'][0]:.2f}, {v['ci'][1]:.2f}]"
                  f"  rel={v['relativ'] if v['relativ'] is None else round(100 * v['relativ'], 1)}%  B jobb: {100 * v['B_jobb_zonak_aranya']:.0f}%")


if __name__ == "__main__":
    main()
