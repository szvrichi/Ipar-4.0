"""Az MQTT-üzenetek sémái.

A mérés minden mennyisége egy {ertek, egyseg, u, allapot} objektum: a szám mellett mindig utazik
a mértékegység, a mérési bizonytalanság és az érvényesség. A parancs a beavatkozó célállapotát és
a döntés okát (stratégia, alapjel) is tartalmazza, így a naplóból visszakövethető.
"""
from __future__ import annotations

import json
import math

from . import parameterek as P
from .epulet import co2_bizonytalansag

MERES_SEMA = "hvac.meres.v1"
PARANCS_SEMA = "hvac.parancs.v1"


def _mennyiseg(ertek, egyseg, u):
    ok = ertek is not None and not (isinstance(ertek, float) and math.isnan(ertek))
    return {"ertek": (round(float(ertek), 2) if ok else None), "egyseg": egyseg,
            "u": (round(float(u), 1) if ok else None), "allapot": "OK" if ok else "ERZEKELO_HIBA"}


def meres_kodol(zona: str, seq: int, t_pub_ns: int, t: float | None, co2: float | None, jelen: bool) -> bytes:
    d = {"sema": MERES_SEMA, "zona": zona, "seq": int(seq), "t_sim_s": seq * P.DT_S, "t_pub_ns": int(t_pub_ns),
         "periodus_s": P.DT_S,
         "homerseklet": _mennyiseg(t, "°C", 0.3),
         "co2": _mennyiseg(co2, "ppm", co2_bizonytalansag(co2) if co2 is not None and not math.isnan(co2) else None),
         "jelenlet": bool(jelen)}
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def parancs_kodol(zona: str, seq: int, t_pub_ns: int, szelep: float, fokozat: int, strategia: str, alapjel: float) -> bytes:
    d = {"sema": PARANCS_SEMA, "zona": zona, "seq": int(seq), "t_pub_ns": int(t_pub_ns),
         "szelep_szazalek": round(float(szelep), 1), "ventilator_fokozat": int(fokozat),
         "strategia": strategia, "alapjel_c": round(float(alapjel), 2)}
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _ellenoriz_mennyiseg(m, egyseg) -> list[str]:
    if not isinstance(m, dict):
        return ["a mennyiség nem objektum"]
    h = []
    if m.get("egyseg") != egyseg:
        h.append(f"hibás mértékegység (várt: {egyseg})")
    if m.get("allapot") not in ("OK", "ERZEKELO_HIBA"):
        h.append("ismeretlen állapot")
    if m.get("allapot") == "OK" and not isinstance(m.get("ertek"), (int, float)):
        h.append("OK állapotban hiányzó érték")
    return h


def meres_olvas(nyers: bytes) -> dict:
    try:
        d = json.loads(nyers.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError(f"nem JSON: {e}") from e
    if not isinstance(d, dict) or d.get("sema") != MERES_SEMA:
        raise ValueError("ismeretlen séma")
    h = []
    for mezo, tipus in (("zona", str), ("seq", int), ("t_pub_ns", int), ("jelenlet", bool)):
        if not isinstance(d.get(mezo), tipus):
            h.append(f"hiányzó vagy hibás mező: {mezo}")
    h += _ellenoriz_mennyiseg(d.get("homerseklet"), "°C") + _ellenoriz_mennyiseg(d.get("co2"), "ppm")
    if not h:
        t = d["homerseklet"]["ertek"]
        if t is not None and not (-30.0 <= t <= 60.0):
            h.append("fizikailag lehetetlen hőmérséklet")
        c = d["co2"]["ertek"]
        if c is not None and not (0.0 <= c <= 10000.0):
            h.append("a CO2 a mérési tartományon kívül")
    if h:
        raise ValueError("; ".join(h))
    return d


def parancs_olvas(nyers: bytes) -> dict:
    try:
        d = json.loads(nyers.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError(f"nem JSON: {e}") from e
    if not isinstance(d, dict) or d.get("sema") != PARANCS_SEMA:
        raise ValueError("ismeretlen séma")
    sz, fo = d.get("szelep_szazalek"), d.get("ventilator_fokozat")
    if not isinstance(sz, (int, float)) or not 0 <= sz <= 100:
        raise ValueError("a szelepállás 0–100% kívül")
    if not isinstance(fo, int) or fo not in (0, 1, 2, 3):
        raise ValueError("ismeretlen ventilátorfokozat")
    if not isinstance(d.get("seq"), int):
        raise ValueError("hiányzó sorszám")
    return d
