"""A kiértékelés mutatói. Az energia mindig a hétfő 00:00-tól kezdődő egy hétre vonatkozik, a komfort
csak a ténylegesen jelenlévő személyekre (EN 16798-1: használati idő)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import parameterek as P


@dataclass
class Naplo:
    """Egy futás teljes lefolyása (T, n) tömbökben – csak a kiértékelt hétre."""
    t_levego: np.ndarray       # valódi levegőhőmérséklet [°C]
    co2: np.ndarray            # valódi CO2 [ppm]
    szemelyek: np.ndarray      # [fő]
    szelep: np.ndarray         # ténylegesen érvényes szelepparancs [%]
    fokozat: np.ndarray        # ténylegesen érvényes ventilátorfokozat [-]
    alapjel: np.ndarray        # a szabályozó alapjele [°C]
    e_futes_kwh: np.ndarray    # (n,) leadott fűtési hő a héten [kWh]
    e_vent_kwh: np.ndarray     # (n,) ventilátor-villamosenergia a héten [kWh]
    terulet_m2: np.ndarray     # (n,)


def zonamutatok(nap: Naplo) -> dict:
    perc = P.DT_S / 60.0
    jelen = nap.szemelyek > 0
    hideg = jelen & (nap.t_levego < P.T_KOMFORT_MIN)
    meleg = jelen & (nap.t_levego > P.T_KOMFORT_MAX)
    rossz_levego = jelen & (nap.co2 > P.CO2_KOMFORT_MAX)
    nyitott = nap.szelep >= 5.0
    szelep_valtas = np.sum(nyitott[1:] != nyitott[:-1], axis=0)
    fokozat_valtas = np.sum(nap.fokozat[1:] != nap.fokozat[:-1], axis=0)
    return {
        "futes_kwh": nap.e_futes_kwh,
        "ventilator_kwh": nap.e_vent_kwh,
        "futes_kwh_m2": nap.e_futes_kwh / nap.terulet_m2,
        "homerseklet_perc": (hideg | meleg).sum(axis=0) * perc,           # zóna-percek a sávon kívül, jelenlétkor
        "hideg_perc": hideg.sum(axis=0) * perc,
        "co2_perc": rossz_levego.sum(axis=0) * perc,
        "homerseklet_szemelyora": ((hideg | meleg) * nap.szemelyek).sum(axis=0) * perc / 60.0,
        "co2_szemelyora": (rossz_levego * nap.szemelyek).sum(axis=0) * perc / 60.0,
        "foghiany_fokora": (np.clip(P.T_KOMFORT_MIN - nap.t_levego, 0, None) * jelen).sum(axis=0) * perc / 60.0,
        "szelep_kapcsolas": szelep_valtas,
        "szelep_ut_szazalek": np.abs(np.diff(nap.szelep, axis=0)).sum(axis=0),
        "fokozat_kapcsolas": fokozat_valtas,
        "jelenleti_perc": jelen.sum(axis=0) * perc,
    }


def osszesit(m: dict, B: int = 1000, mag: int = 11) -> dict:
    """Zónánkénti mutatókból zónaátlag (heti, egy zónára) 95%-os bootstrap-intervallummal."""
    n = len(m["futes_kwh"])
    rng = np.random.default_rng(mag)
    ki = {}
    for kulcs, ertek in m.items():
        ertek = np.asarray(ertek, dtype=float)
        bs = [ertek[rng.integers(0, n, n)].mean() for _ in range(B)]
        ki[kulcs] = float(ertek.mean())
        ki[kulcs + "_ci"] = [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]
    return ki
