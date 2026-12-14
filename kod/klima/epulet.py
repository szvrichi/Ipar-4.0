"""A fizikai folyamat (zónák hő- és CO2-mérlege) és a mérési lánc (érzékelők).

Termikus modell zónánként (kétcsomópontos RC-modell):
    C_l · dT_l/dt = H_ls·(T_sz − T_l) + H_lk·(T_k − T_l) + H_v·(T_k − T_l) + f·Q_rad + Q_bels + Q_nap/2
    C_sz · dT_sz/dt = H_ls·(T_l − T_sz) + H_szk·(T_k − T_sz) + (1 − f)·Q_rad + Q_nap/2
CO2-mérleg:
    dc/dt = G·1e6/V + (V̇/V)·(c_k − c)

Minden művelet vektorizált a zónák (n) mentén, így ugyanaz a kód fut 4 zónára (MQTT-hurok)
és több száz zónára (Monte Carlo).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import parameterek as P
from .kornyezet import Forgatokonyv


@dataclass
class Meres:
    t_levego: np.ndarray     # mért levegőhőmérséklet [°C], 0,1 °C-os kvantálással
    co2: np.ndarray          # mért CO2-koncentráció [ppm], 1 ppm-es kvantálással
    jelenlet: np.ndarray     # PIR jelenlétérzékelő [bool]


class Epulet:
    def __init__(self, fk: Forgatokonyv, mag: int, t_kezdeti: float = 19.0):
        self.fk = fk
        z = fk.zonak
        n = len(z.nevek)
        self.n = n
        self.rng = np.random.default_rng(mag + 7919)        # érzékelőzaj – a forgatókönyvtől független folyam
        self.t_levego = np.full(n, t_kezdeti)
        self.t_szerkezet = np.full(n, t_kezdeti)
        self.co2 = np.full(n, P.CO2_KULSO)
        self.szelep_valodi = np.zeros(n)                     # a termoelektromos szelepmozgató tényleges állása [0..1]
        # érzékelők állapota és egyedi (rendszeres) hibái
        self.t_erz = self.t_levego.copy()
        self.co2_erz = self.co2.copy()
        self.t_eltolas = self.rng.normal(0.0, P.T_ERZ_ELTOLAS_SZORAS, n)
        self.co2_eltolas = self.rng.normal(0.0, 10.0, n)
        self.co2_erosites = self.rng.normal(0.0, 0.01, n)
        # energia-összesítők [J]
        self.e_futes = np.zeros(n)
        self.e_ventilator = np.zeros(n)

    def _kulso(self, tomb, k):
        x = tomb[k]
        return np.broadcast_to(x, (self.n,)) if np.ndim(x) == 0 else x

    def lepes(self, k: int, szelep: np.ndarray, fokozat: np.ndarray):
        """Egy 60 s-os periódus a beavatkozók adott állása mellett (szelep 0..100 %, fokozat 0..3)."""
        z = self.fk.zonak
        T_k = self._kulso(self.fk.t_kulso, k)
        G_nap = self._kulso(self.fk.sugarzas, k)
        fo = self.fk.szemelyek[k]
        leghozam = np.asarray(P.LEGHOZAM_FOKOZAT)[np.asarray(fokozat, dtype=int)] / 3600.0      # [m3/s]
        infiltracio = P.INFILTRACIO_ACH * z.terfogat_m3 / 3600.0
        H_v = P.RHO_CP * (leghozam * (1 - P.HOVISSZANYERES) + infiltracio)                      # [W/K]
        Q_bels = fo * P.SZEMELY_HO_W + np.where(fo > 0, 8.0, 1.0) * z.terulet_m2               # személyek + gépek
        Q_nap = G_nap * z.napnyereseg_m2
        G_co2 = fo * P.SZEMELY_CO2_M3S
        szelep_cel = np.clip(np.asarray(szelep, dtype=float), 0, 100) / 100.0
        h = P.DT_S / P.ALLEPES
        for _ in range(P.ALLEPES):
            # termoelektromos szelepmozgató: elsőrendű, 180 s időállandó
            self.szelep_valodi += (szelep_cel - self.szelep_valodi) * h / 180.0
            Q_rad = self.szelep_valodi * P.RADIATOR_MAX_W
            dTl = (z.H_lev_szerk * (self.t_szerkezet - self.t_levego) + (z.H_lev_kulso + H_v) * (T_k - self.t_levego)
                   + P.RADIATOR_KONVEKTIV * Q_rad + Q_bels + 0.5 * Q_nap) / z.C_levego
            dTsz = (z.H_lev_szerk * (self.t_levego - self.t_szerkezet) + z.H_szerk_kulso * (T_k - self.t_szerkezet)
                    + (1 - P.RADIATOR_KONVEKTIV) * Q_rad + 0.5 * Q_nap) / z.C_szerkezet
            dc = G_co2 * 1e6 / z.terfogat_m3 + (leghozam + infiltracio) / z.terfogat_m3 * (P.CO2_KULSO - self.co2)
            self.t_levego = self.t_levego + h * dTl
            self.t_szerkezet = self.t_szerkezet + h * dTsz
            self.co2 = self.co2 + h * dc
            self.e_futes += Q_rad * h
            self.e_ventilator += P.SFP_W_PER_M3S * leghozam * h
            # érzékelők dinamikája
            self.t_erz += (self.t_levego - self.t_erz) * h / P.T_ERZ_IDOALLANDO_S
            self.co2_erz += (self.co2 - self.co2_erz) * h / P.CO2_ERZ_IDOALLANDO_S

    def meres(self, k: int) -> Meres:
        """A periódus végén kiolvasott érzékelőértékek (eltolás, zaj, kvantálás)."""
        t = self.t_erz + self.t_eltolas + self.rng.normal(0.0, P.T_ERZ_ZAJ, self.n)
        c = self.co2_erz * (1 + self.co2_erosites) + self.co2_eltolas + self.rng.normal(0.0, 5.0, self.n)
        jelen = (self.fk.szemelyek[k] > 0) & (self.rng.random(self.n) > 0.02)   # a PIR percenként 2%-ban téveszt
        return Meres(np.round(t / P.T_ERZ_FELBONTAS) * P.T_ERZ_FELBONTAS,
                     np.round(np.maximum(c, 0.0) / P.CO2_ERZ_FELBONTAS) * P.CO2_ERZ_FELBONTAS,
                     jelen)


def co2_bizonytalansag(c: np.ndarray) -> np.ndarray:
    """Az NDIR-érzékelő gyártói pontossága (±(30 ppm + 3%)) mint a mérés határa [ppm]."""
    return P.CO2_ERZ_ABS + P.CO2_ERZ_REL * np.asarray(c, dtype=float)
