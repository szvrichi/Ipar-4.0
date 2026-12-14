"""Gazdasági kiértékelés: a két stratégia energiaköltsége egy fűtési idényre vetítve, a B stratégia
beruházásának megtérülése és érzékenységvizsgálat.

Bemenet:  eredmenyek/mc_racs_<mag>.json (monte_carlo.py)
Kimenet:  eredmenyek/gazdasag_<mag>.json
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import pandas as pd


@dataclass
class Feltetelezesek:
    hoar_ft_kwh: float = 35.0          # a leadott fűtési hő ára (gázkazán, ~92% hatásfok) [Ft/kWh]
    villamos_ft_kwh: float = 80.0      # villamos energia ára [Ft/kWh]
    egyenerteku_het: float = 18.0      # a fűtési idény energiaigénye decemberi hetekben kifejezve [hét]
    beruhazas_ft_zona: float = 90_000.0    # kombinált CO2/hőm./PIR érzékelő ~40e, arányos szelepmozgató ~20e, integráció ~30e [Ft/zóna]
    uzemeltetes_ft_zona_ev: float = 3_000.0  # CO2-érzékelő ellenőrzése, hálózat, karbantartás [Ft/zóna/év]
    elettartam_ev: int = 10


def eves_koltseg(sor: dict, f: Feltetelezesek) -> float:
    """Egy zóna idényre vetített energiaköltsége [Ft/év]."""
    return f.egyenerteku_het * (sor["futes_kwh"] * f.hoar_ft_kwh + sor["ventilator_kwh"] * f.villamos_ft_kwh)


def megterules(alap: dict, uj: dict, f: Feltetelezesek) -> dict:
    megtakaritas = eves_koltseg(alap, f) - eves_koltseg(uj, f) - f.uzemeltetes_ft_zona_ev
    return {"alap_ft_ev": eves_koltseg(alap, f), "uj_ft_ev": eves_koltseg(uj, f),
            "netto_megtakaritas_ft_ev": megtakaritas,
            "megterules_ev": f.beruhazas_ft_zona / megtakaritas if megtakaritas > 0 else float("inf")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mag", type=int, default=2026)
    ap.add_argument("--mappa", default="eredmenyek")
    a = ap.parse_args()
    m = Path(a.mappa)
    df = pd.DataFrame(json.loads((m / f"mc_racs_{a.mag}.json").read_text(encoding="utf-8")))
    alapA = df[(df.strategia == "A") & (df.p_alapjel == 21.5) & (df.p_fokozat == 2) & (df.p_hiszterezis == 0.6)].iloc[0].to_dict()
    alapB = df[(df.strategia == "B") & (df.p_alapjel == 21.5) & (df.p_co2_kuszob == 800) & (df.p_keszenlet == 20.0)].iloc[0].to_dict()
    f = Feltetelezesek()
    eredmeny = {"feltetelezesek": asdict(f), "alapeset": megterules(alapA, alapB, f)}
    valtozatok = {"hoar_ft_kwh": [20.0, 50.0], "villamos_ft_kwh": [50.0, 120.0], "egyenerteku_het": [12.0, 24.0],
                  "beruhazas_ft_zona": [45_000.0, 180_000.0]}
    eredmeny["erzekenyseg"] = [{"parameter": k, "ertek": v, **megterules(alapA, alapB, replace(f, **{k: v}))}
                               for k, ertekek in valtozatok.items() for v in ertekek]
    (m / f"gazdasag_{a.mag}.json").write_text(json.dumps(eredmeny, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(eredmeny["alapeset"], ensure_ascii=False))
    for s in eredmeny["erzekenyseg"]:
        print(s["parameter"], s["ertek"], round(s["netto_megtakaritas_ft_ev"]), round(s["megterules_ev"], 2))


if __name__ == "__main__":
    main()
