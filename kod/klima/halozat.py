"""A kommunikációs csatorna hibáinak modellje és a beavatkozó helyi védelme.

Ugyanezt az osztályt használja a hálózat nélküli futtató és az MQTT-n keresztül futó szimulátor
is, így a hibainjektálás mindkét esetben bitre azonos eredményt ad.

  * mérésvesztés:   a zóna mérése nem jut el a szabályozóhoz (a szabályozó NaN-t lát)
  * parancsvesztés: a parancs nem jut el a beavatkozóhoz (az utolsó érvényes parancs marad)
  * késleltetés:    a parancs d periódussal később érvényesül
  * kiesés:         egy időablakban minden üzenet elvész
  * watchdog:       ha a beavatkozó W perióduson át nem kap parancsot, tartalék üzemmódba vált:
                    – "helyi" (alapértelmezés): a beavatkozó saját hőmérőjével egyszerű kétállású
                      termosztátként szabályoz (20–21 °C), a ventilátor 1. fokozaton fut (minimális légcsere);
                    – "fix": rögzített szelepállás (30%) és 1. ventilátorfokozat – az első változat.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np


@dataclass
class HalozatiHibak:
    meres_vesztes: float = 0.0
    parancs_vesztes: float = 0.0
    kesleltetes_lepes: int = 0
    kiesesek: list = field(default_factory=list)   # [(kezdő lépés, záró lépés), …] – minden zónára
    watchdog_lepes: int = 10
    tartalek_mod: str = "helyi"
    tartalek_szelep: float = 30.0
    tartalek_fokozat: int = 1
    tartalek_also: float = 20.0
    tartalek_felso: float = 21.0
    mag: int = 4242


class Csatorna:
    def __init__(self, n: int, h: HalozatiHibak | None = None):
        self.n = n
        self.h = h or HalozatiHibak()
        self.rng = np.random.default_rng(self.h.mag)
        self.sor = deque()
        self.szelep = np.zeros(n)
        self.fokozat = np.zeros(n, dtype=int)
        self.utolso_parancs = np.zeros(n, dtype=int)   # lépésszám
        self.tartalekban = np.zeros(n, dtype=bool)
        self.tartalek_nyitva = np.zeros(n, dtype=bool)
        self.esemenyek = []                             # (lépés, zóna, esemény)

    def kiesik(self, k: int) -> bool:
        return any(a <= k < b for a, b in self.h.kiesesek)

    def meres_atvitel(self, k: int) -> np.ndarray:
        """Mely zónák mérése jut át (bool, n)."""
        at = self.rng.random(self.n) >= self.h.meres_vesztes
        return at & (not self.kiesik(k))

    def parancs_atvitel(self, k: int, szelep, fokozat, megerkezett=None, t_helyi=None):
        """A k-adik lépésben kiadott parancsok átvitele; visszaadja a ténylegesen érvényes beavatkozást."""
        at = (self.rng.random(self.n) >= self.h.parancs_vesztes) & (not self.kiesik(k))
        if megerkezett is not None:
            at &= megerkezett
        self.sor.append((k, np.asarray(szelep, float).copy(), np.asarray(fokozat, int).copy(), at))
        while self.sor and self.sor[0][0] <= k - self.h.kesleltetes_lepes:
            _, sz, fo, a = self.sor.popleft()
            self.szelep = np.where(a, sz, self.szelep)
            self.fokozat = np.where(a, fo, self.fokozat)
            self.utolso_parancs = np.where(a, k, self.utolso_parancs)
            for z in np.nonzero(a & self.tartalekban)[0]:
                self.esemenyek.append((k, int(z), "PARANCS_HELYREALLT"))
            self.tartalekban &= ~a
        csend = (k - self.utolso_parancs) > self.h.watchdog_lepes
        for z in np.nonzero(csend & ~self.tartalekban)[0]:
            self.esemenyek.append((k, int(z), "WATCHDOG_TARTALEK"))
        self.tartalekban |= csend
        if self.h.tartalek_mod == "helyi" and t_helyi is not None:
            t = np.asarray(t_helyi, float)
            self.tartalek_nyitva = np.where(t < self.h.tartalek_also, True,
                                            np.where(t > self.h.tartalek_felso, False, self.tartalek_nyitva))
            tartalek = np.where(self.tartalek_nyitva, 100.0, 0.0)
        else:
            tartalek = np.full(self.n, self.h.tartalek_szelep)
        szelep_ki = np.where(self.tartalekban, tartalek, self.szelep)
        fokozat_ki = np.where(self.tartalekban, self.h.tartalek_fokozat, self.fokozat)
        return szelep_ki, fokozat_ki.astype(int)
