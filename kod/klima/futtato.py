"""A zárt hurok hálózat nélküli (folyamaton belüli) futtatása.

A mérés → üzenet → szabályozó → parancs → csatorna → beavatkozó lánc minden lépése ugyanazokat a
függvényeket hívja, mint az MQTT-csomópontok (kódolás, kerekítés, hibamodell), ezért ez a futtatás
az MQTT-n keresztüli futás bitre pontos referenciája.
"""
from __future__ import annotations

import numpy as np

from .epulet import Epulet
from .halozat import Csatorna, HalozatiHibak
from .kornyezet import KIERTEKELES_KEZDETE, Forgatokonyv
from .mutatok import Naplo
from .szabalyozok import letrehoz
from .uzenet import meres_kodol, meres_olvas


def erzekelo_hiba_maszk(fk: Forgatokonyv, hibak: list) -> tuple[np.ndarray, np.ndarray]:
    """[(zóna index, 'homerseklet'|'co2', kezdő lépés, záró lépés)] → (T, n) bool maszkok."""
    T, n = fk.lepesek, len(fk.zonak.nevek)
    mt, mc = np.zeros((T, n), bool), np.zeros((T, n), bool)
    for z, mennyiseg, a, b in hibak:
        (mt if mennyiseg == "homerseklet" else mc)[a:b, z] = True
    return mt, mc


def uzeneten_at(fk, k, meres, atjut, mt, mc):
    """A mérés kódolása és visszaolvasása – pontosan az, amit a szabályozó az MQTT-n kapna."""
    n = len(fk.zonak.nevek)
    t = np.full(n, np.nan)
    c = np.full(n, np.nan)
    j = np.zeros(n, bool)
    for z in range(n):
        if not atjut[z]:
            continue
        d = meres_olvas(meres_kodol(fk.zonak.nevek[z], k, 0,
                                    None if mt[k, z] else meres.t_levego[z],
                                    None if mc[k, z] else meres.co2[z], meres.jelenlet[z]))
        t[z] = np.nan if d["homerseklet"]["ertek"] is None else d["homerseklet"]["ertek"]
        c[z] = np.nan if d["co2"]["ertek"] is None else d["co2"]["ertek"]
        j[z] = d["jelenlet"]
    return t, c, j


def parancs_kerekites(szelep, fokozat):
    return np.round(np.asarray(szelep, float), 1), np.asarray(fokozat, int)


def futtat(fk: Forgatokonyv, strategia: str, parameterek: dict | None = None, hibak: HalozatiHibak | None = None,
           erzekelo_hibak: list | None = None, uzenet_szimulacio: bool = True, mag_meres: int | None = None):
    n = len(fk.zonak.nevek)
    ep = Epulet(fk, fk.mag if mag_meres is None else mag_meres)
    sz = letrehoz(strategia, n, **(parameterek or {}))
    cs = Csatorna(n, hibak)
    mt, mc = erzekelo_hiba_maszk(fk, erzekelo_hibak or [])
    T = fk.lepesek
    rec = {k: np.zeros((T, n)) for k in ("t_levego", "co2", "szelep", "fokozat", "alapjel", "t_mert", "co2_mert")}
    e0f = e0v = None
    for k in range(T):
        if k == KIERTEKELES_KEZDETE:
            e0f, e0v = ep.e_futes.copy(), ep.e_ventilator.copy()
        m = ep.meres(k)
        atjut = cs.meres_atvitel(k)
        if uzenet_szimulacio:
            t, c, j = uzeneten_at(fk, k, m, atjut, mt, mc)
        else:
            t = np.where(atjut & ~mt[k], m.t_levego, np.nan)
            c = np.where(atjut & ~mc[k], m.co2, np.nan)
            j = np.where(atjut, m.jelenlet, False)
        szelep, fokozat, sp = sz.lepes(k, t, c, j)
        szelep, fokozat = parancs_kerekites(szelep, fokozat)
        sz_ki, fo_ki = cs.parancs_atvitel(k, szelep, fokozat, t_helyi=m.t_levego)
        rec["t_levego"][k], rec["co2"][k] = ep.t_levego, ep.co2
        rec["szelep"][k], rec["fokozat"][k], rec["alapjel"][k] = sz_ki, fo_ki, sp
        rec["t_mert"][k], rec["co2_mert"][k] = t, c
        ep.lepes(k, sz_ki, fo_ki)
    s = slice(KIERTEKELES_KEZDETE, T)
    naplo = Naplo(rec["t_levego"][s], rec["co2"][s], fk.szemelyek[s], rec["szelep"][s], rec["fokozat"][s],
                  rec["alapjel"][s], (ep.e_futes - e0f) / 3.6e6, (ep.e_ventilator - e0v) / 3.6e6, fk.zonak.terulet_m2)
    return naplo, rec, cs.esemenyek
