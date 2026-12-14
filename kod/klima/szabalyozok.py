"""A két szabályozási stratégia.

(A) IdoprogramosTermosztat – a kiindulási alap: rögzített heti időprogram, kétállású (nyit/zár)
    szelep hiszterézissel, munkaidőben állandó ventilátorfokozat.
(B) IgenyvezereltSzabalyozo – jelenlétfüggő alapjel (komfort / készenlét / éjszakai), optimális
    indítás, folytonos PI-szelepszabályozás és CO2-alapú, igényvezérelt szellőzés.

Mindkét osztály vektorizált: egy hívás n zóna egy-egy mérését dolgozza fel. A NaN érték
érvénytelen mérés (érzékelőhiba vagy elveszett üzenet); ilyenkor a stratégia biztonságos
tartalékviselkedésre vált.
"""
from __future__ import annotations

import numpy as np

from . import parameterek as P


def nap_ora(k: int):
    """0 = vasárnap; a kornyezet.py forgatókönyvei vasárnap 00:00-kor indulnak."""
    return (k // P.LEPES_NAPONTA) % 7, (k % P.LEPES_NAPONTA) * P.DT_S / 3600.0


def munkanap(nap: int) -> bool:
    return 1 <= nap <= 5


class IdoprogramosTermosztat:
    nev = "A"

    def __init__(self, n: int, alapjel: float = 21.5, hiszterezis: float = 0.6, fokozat: int = 2,
                 csokkentett: float = 17.0, program=(6.0, 18.0), szellozes=(7.0, 18.0)):
        self.n = n
        self.alapjel = float(alapjel)
        self.hiszterezis = float(hiszterezis)
        self.fokozat = int(fokozat)
        self.csokkentett = float(csokkentett)
        self.program = program
        self.szellozes = szellozes
        self.nyitva = np.zeros(n, dtype=bool)

    def aktualis_alapjel(self, k: int) -> np.ndarray:
        nap, ora = nap_ora(k)
        komfort = munkanap(nap) and self.program[0] <= ora < self.program[1]
        return np.full(self.n, self.alapjel if komfort else self.csokkentett)

    def lepes(self, k: int, t: np.ndarray, co2: np.ndarray, jelen: np.ndarray):
        sp = self.aktualis_alapjel(k)
        ervenyes = ~np.isnan(t)
        tt = np.where(ervenyes, t, sp)
        self.nyitva = np.where(ervenyes & (tt < sp - self.hiszterezis / 2), True,
                               np.where(ervenyes & (tt > sp + self.hiszterezis / 2), False, self.nyitva))
        nap, ora = nap_ora(k)
        vent = self.fokozat if (munkanap(nap) and self.szellozes[0] <= ora < self.szellozes[1]) else 0
        return np.where(self.nyitva, 100.0, 0.0), np.full(self.n, vent, dtype=int), sp


class IgenyvezereltSzabalyozo:
    nev = "B"

    def __init__(self, n: int, alapjel: float = 21.5, co2_kuszob: float = 800.0, keszenlet: float = 20.0,
                 ejszakai: float = 16.0, kp: float = 60.0, ti_s: float = 1800.0, tartas_perc: int = 20,
                 felfutes_k_per_h: float = 1.5, cel_ora: float = 7.5):
        self.n = n
        self.alapjel = float(alapjel)
        self.co2_kuszob = float(co2_kuszob)
        self.keszenlet = float(keszenlet)
        self.ejszakai = float(ejszakai)
        self.kp = kp
        self.ti = ti_s
        self.tartas = tartas_perc
        self.felfutes = felfutes_k_per_h
        self.cel_ora = cel_ora
        self.integral = np.zeros(n)
        self.utolso_jelen = np.full(n, -10**9)
        self.fokozat = np.zeros(n, dtype=int)
        self.utolso_t = np.full(n, np.nan)
        self.elofutes = np.zeros(n, dtype=bool)
        self.nyitott = np.zeros(n, dtype=bool)
        self.utolso_co2 = np.full(n, np.nan)
        self.utolso_co2_k = np.full(n, -10**9)
        self.co2_tartas = 10           # ennyi periódusig használja az utolsó érvényes CO2-értéket

    def aktualis_alapjel(self, k: int, t: np.ndarray) -> np.ndarray:
        nap, ora = nap_ora(k)
        foglalt = (k - self.utolso_jelen) <= self.tartas
        if not munkanap(nap):
            self.elofutes[:] = False
            return np.where(foglalt, self.alapjel, self.ejszakai)
        if ora < self.cel_ora:
            # optimális indítás: annyival a célidőpont előtt kezd fűteni, amennyi a becsült felfutáshoz kell;
            # az indítás után a célidőpontig bekapcsolva marad
            hiany = np.clip(self.alapjel - np.where(np.isnan(t), self.ejszakai, t), 0.0, None)
            kezdes = np.maximum(self.cel_ora - hiany / self.felfutes, 3.0)
            self.elofutes = self.elofutes | (ora >= kezdes)
            return np.where(foglalt | self.elofutes, self.alapjel, self.ejszakai)
        self.elofutes[:] = False
        if ora < 18.0:
            return np.where(foglalt, self.alapjel, self.keszenlet)
        return np.where(foglalt, self.alapjel, self.ejszakai)

    def lepes(self, k: int, t: np.ndarray, co2: np.ndarray, jelen: np.ndarray):
        jelen = np.asarray(jelen, dtype=bool)
        self.utolso_jelen = np.where(jelen, k, self.utolso_jelen)
        # érvénytelen hőmérséklet esetén az utolsó érvényes értékkel számol (tartás)
        t_hasznalt = np.where(np.isnan(t), self.utolso_t, t)
        self.utolso_t = t_hasznalt
        sp = self.aktualis_alapjel(k, t_hasznalt)
        e = np.where(np.isnan(t_hasznalt), 0.0, sp - t_hasznalt)
        u_nyers = self.kp * e + self.integral
        # integrálás csak akkor, ha a kimenet nincs telítésben (anti-windup)
        telitett = ((u_nyers >= 100.0) & (e > 0)) | ((u_nyers <= 0.0) & (e < 0))
        # integrálás csak friss mérésnél: elavult (tartott) értékkel nem halmoz fel hibát
        friss_t = ~np.isnan(t)
        self.integral = np.where(telitett | ~friss_t, self.integral, self.integral + self.kp * e * P.DT_S / self.ti)
        self.integral = np.clip(self.integral, 0.0, 100.0)
        u = np.clip(self.kp * e + self.integral, 0.0, 100.0)
        # minimális nyitás hiszterézissel: 8% alatt zár, 15% felett nyit – kis terhelésnél nem „kattog” a szelep
        self.nyitott = np.where(self.nyitott, u >= 8.0, u > 15.0)
        szelep = np.where(self.nyitott, np.round(u / 5.0) * 5.0, 0.0)   # 5%-os lépcsők

        foglalt = (k - self.utolso_jelen) <= self.tartas
        c1, c2 = self.co2_kuszob, self.co2_kuszob + 200.0
        # egy-egy elveszett CO2-mérés nem kapcsol tartalékra: az utolsó érvényes érték 10 percig használható
        friss_c = ~np.isnan(co2)
        self.utolso_co2 = np.where(friss_c, co2, self.utolso_co2)
        self.utolso_co2_k = np.where(friss_c, k, self.utolso_co2_k)
        ervenyes_co2 = friss_c | ((k - self.utolso_co2_k <= self.co2_tartas) & ~np.isnan(self.utolso_co2))
        cc = np.where(ervenyes_co2, self.utolso_co2, 0.0)
        cel = np.where(cc > c2, 3, np.where(cc > c1, 2, 1))
        # hiszterézis lefelé: csak 50 ppm-mel a küszöb alatt lép vissza
        lefele_tilt = ((self.fokozat == 3) & (cc > c2 - 50)) | ((self.fokozat == 2) & (cc > c1 - 50))
        cel = np.where((cel < self.fokozat) & lefele_tilt, self.fokozat, cel)
        nap, ora = nap_ora(k)
        cel = np.where(foglalt, cel, np.where(cc > 600.0, 1, 0))           # üres zóna: átöblítés 600 ppm-ig
        # CO2-érzékelő hibája esetén időprogram szerinti tartalékszellőzés
        tartalek = 2 if (munkanap(nap) and 7.0 <= ora < 18.0) else 0
        self.fokozat = np.where(ervenyes_co2, cel, tartalek).astype(int)
        return szelep, self.fokozat.copy(), sp


def letrehoz(nev: str, n: int, **parameterek):
    if nev == "A":
        return IdoprogramosTermosztat(n, **parameterek)
    if nev == "B":
        return IgenyvezereltSzabalyozo(n, **parameterek)
    raise ValueError(nev)
