"""A rendszer környezete: időjárás, jelenlét és a zónák fizikai paraméterei.

Egy forgatókönyv 8 napot ír le vasárnap 00:00-tól. Az első nap a termikus felfutás
(bemelegítés), a kiértékelés a hétfő 00:00 és a következő hétfő 00:00 közötti hétre vonatkozik.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import parameterek as P

NAPOK = 8
KIERTEKELES_KEZDETE = P.LEPES_NAPONTA  # hétfő 00:00


@dataclass
class Zonak:
    nevek: list
    terulet_m2: np.ndarray
    terfogat_m3: np.ndarray
    C_levego: np.ndarray       # a levegő és a berendezés hőkapacitása [J/K]
    C_szerkezet: np.ndarray    # az épületszerkezet hőkapacitása [J/K]
    H_lev_szerk: np.ndarray    # levegő–szerkezet hőátadás [W/K]
    H_lev_kulso: np.ndarray    # levegő–külső (ablakok) hőátbocsátás [W/K]
    H_szerk_kulso: np.ndarray  # szerkezet–külső hőátbocsátás [W/K]
    napnyereseg_m2: np.ndarray # napsugárzás → hőnyereség szorzó [m2] (ablakfelület · g · tájolás)


@dataclass
class Forgatokonyv:
    zonak: Zonak
    t_kulso: np.ndarray      # (T,) külső hőmérséklet [°C]
    sugarzas: np.ndarray     # (T,) globális sugárzás [W/m2]
    szemelyek: np.ndarray    # (T, n) jelenlévő személyek száma [fő]
    mag: int

    @property
    def lepesek(self) -> int:
        return len(self.t_kulso)

    def nap_ora(self, k: int):
        """A k-adik lépés napja (0 = vasárnap, 1 = hétfő, …) és órája."""
        return (k // P.LEPES_NAPONTA) % 7, (k % P.LEPES_NAPONTA) * P.DT_S / 3600.0


def zonak_letrehoz(rng: np.random.Generator, n: int = 4) -> Zonak:
    """Három iroda és egy tárgyaló; a paraméterek ±15%-os egyedi szórással."""
    alap_terulet = np.array([40.0, 40.0, 36.0, 30.0][:n] + [40.0] * max(0, n - 4))
    szorzo = lambda: rng.uniform(0.85, 1.15, n)
    A = alap_terulet
    V = A * 3.0
    return Zonak(
        nevek=[f"Z{i + 1}" for i in range(n)],
        terulet_m2=A,
        terfogat_m3=V,
        C_levego=6.0 * V * P.RHO_CP * szorzo(),
        C_szerkezet=80e3 * A * szorzo(),
        H_lev_szerk=2.5 * 2.5 * A * szorzo(),
        H_lev_kulso=0.30 * A * szorzo(),
        H_szerk_kulso=0.45 * A * szorzo(),
        napnyereseg_m2=0.15 * A * 0.5 * 1.3 * szorzo(),
    )


def idojaras(rng: np.random.Generator, T: int):
    """Decemberi győri időjárás: napi menet, több napos frontok, napi felhőzet."""
    ora = np.arange(T) * P.DT_S / 3600.0
    nap = (ora // 24).astype(int)
    napi_ora = ora % 24
    atlag = rng.normal(1.0, 2.0)
    amplitudo = rng.uniform(1.5, 4.0, NAPOK + 1)[nap]
    # lassú frontkomponens: Ornstein–Uhlenbeck-folyamat óránként, 2 napos időállandóval, 2,5 °C szórással
    orak = int(np.ceil(T * P.DT_S / 3600.0)) + 2
    front = np.zeros(orak)
    a = np.exp(-1.0 / 48.0)
    for i in range(1, orak):
        front[i] = a * front[i - 1] + np.sqrt(1 - a * a) * 2.5 * rng.normal()
    front_t = np.interp(ora, np.arange(orak), front)
    t_kulso = atlag + front_t + amplitudo * np.sin(2 * np.pi * (napi_ora - 8.0) / 24.0)

    felhozet = rng.uniform(0.0, 1.0, NAPOK + 1)[nap]
    tiszta = 220.0 * np.clip(np.sin(np.pi * (napi_ora - 7.75) / 8.5), 0.0, None)
    sugarzas = tiszta * (0.2 + 0.8 * (1.0 - felhozet))
    return t_kulso, sugarzas


def jelenlet(rng: np.random.Generator, T: int, n: int) -> np.ndarray:
    """Hétköznapi irodai jelenlét; az utolsó zóna tárgyaló, véletlenszerű megbeszélésekkel."""
    sz = np.zeros((T, n), dtype=int)
    for nap in range(NAPOK):
        if nap % 7 in (0, 6):          # vasárnap, szombat
            continue
        k0 = nap * P.LEPES_NAPONTA
        idx = lambda h: k0 + int(np.clip(h, 0, 24) * 60)
        for z in range(n - 1):        # irodák
            for _ in range(rng.integers(2, 5)):
                if rng.random() < 0.10:   # szabadság, home office
                    continue
                be = np.clip(rng.normal(8.0, 0.5), 7.0, 10.0)
                ki = np.clip(rng.normal(16.5, 0.75), 14.0, 19.0)
                sz[idx(be):idx(ki), z] += 1
                if rng.random() < 0.6:   # ebédszünet
                    e = rng.uniform(11.75, 12.75)
                    sz[idx(e):idx(e + 0.75), z] -= 1
        for _ in range(rng.poisson(1.5)):  # tárgyaló
            kezd = rng.integers(18, 33) / 2.0      # 9:00 … 16:00, félórás rácson
            hossz = rng.choice([1.0, 1.5, 2.0])
            sz[idx(kezd):idx(kezd + hossz), n - 1] += rng.integers(4, 9)
    sz[:, n - 1] = np.minimum(sz[:, n - 1], 10)   # a tárgyaló befogadóképessége
    return np.clip(sz, 0, None)


def osszefuz(lista: list[Forgatokonyv]) -> Forgatokonyv:
    """Több forgatókönyv egyetlen, sok zónás forgatókönyvvé fűzése (a Monte Carlo vektorizálásához).
    Minden zóna a saját forgatókönyvének időjárását kapja."""
    n_egy = [len(f.zonak.nevek) for f in lista]
    zonak = Zonak(
        nevek=[f"F{f.mag}_{z}" for f in lista for z in f.zonak.nevek],
        **{mezo: np.concatenate([getattr(f.zonak, mezo) for f in lista])
           for mezo in ("terulet_m2", "terfogat_m3", "C_levego", "C_szerkezet", "H_lev_szerk", "H_lev_kulso",
                        "H_szerk_kulso", "napnyereseg_m2")})
    t_kulso = np.column_stack([np.repeat(f.t_kulso[:, None], n, axis=1) for f, n in zip(lista, n_egy)])
    sugarzas = np.column_stack([np.repeat(f.sugarzas[:, None], n, axis=1) for f, n in zip(lista, n_egy)])
    return Forgatokonyv(zonak, t_kulso, sugarzas, np.hstack([f.szemelyek for f in lista]), lista[0].mag)


def letrehoz(mag: int, n: int = 4) -> Forgatokonyv:
    rng = np.random.default_rng(mag)
    T = NAPOK * P.LEPES_NAPONTA
    zonak = zonak_letrehoz(rng, n)
    t_kulso, sugarzas = idojaras(rng, T)
    return Forgatokonyv(zonak, t_kulso, sugarzas, jelenlet(rng, T, n), mag)
