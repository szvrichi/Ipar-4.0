"""A fizikai modell ellenőrzése analitikusan számolható állandósult állapotokon."""
import numpy as np
import pytest

from klima import kornyezet
from klima import parameterek as P
from klima.epulet import Epulet


def allando_forgatokonyv(t_kulso=0.0, szemelyek=0, napok=6):
    fk = kornyezet.letrehoz(5)
    T = napok * P.LEPES_NAPONTA
    return kornyezet.Forgatokonyv(fk.zonak, np.full(T, t_kulso), np.zeros(T), np.full((T, 4), szemelyek, dtype=int), 5)


def test_reprodukalhato_forgatokonyv():
    a, b = kornyezet.letrehoz(77), kornyezet.letrehoz(77)
    assert np.array_equal(a.t_kulso, b.t_kulso) and np.array_equal(a.szemelyek, b.szemelyek)
    assert not np.array_equal(a.t_kulso, kornyezet.letrehoz(78).t_kulso)


def test_hetvegen_nincs_jelenlet():
    fk = kornyezet.letrehoz(3)
    nap = np.arange(fk.lepesek) // P.LEPES_NAPONTA % 7
    assert fk.szemelyek[(nap == 0) | (nap == 6)].sum() == 0
    assert fk.szemelyek[:, 3].max() <= 10


def test_allandosult_homerseklet_egyezik_az_analitikussal():
    """Állandó 50%-os szelep, 0 °C kint, üres zóna: a hőmérleg zárt alakban megoldható."""
    fk = allando_forgatokonyv(napok=15)   # a szerkezet időállandója ~2 nap
    ep = Epulet(fk, 1, t_kezdeti=10.0)
    for k in range(fk.lepesek):
        ep.lepes(k, np.full(4, 50.0), np.zeros(4, dtype=int))
    z = fk.zonak
    Q = 0.5 * P.RADIATOR_MAX_W
    H_inf = P.RHO_CP * P.INFILTRACIO_ACH * z.terfogat_m3 / 3600.0
    Q_bels = 1.0 * z.terulet_m2
    # két egyenlet: a levegő- és a szerkezetcsomópont mérlege állandósult állapotban
    for i in range(4):
        A = np.array([[z.H_lev_szerk[i] + z.H_lev_kulso[i] + H_inf[i], -z.H_lev_szerk[i]],
                      [-z.H_lev_szerk[i], z.H_lev_szerk[i] + z.H_szerk_kulso[i]]])
        b = np.array([P.RADIATOR_KONVEKTIV * Q + Q_bels[i], (1 - P.RADIATOR_KONVEKTIV) * Q])
        t_l, t_sz = np.linalg.solve(A, b)
        assert ep.t_levego[i] == pytest.approx(t_l, abs=0.05)
        assert ep.t_szerkezet[i] == pytest.approx(t_sz, abs=0.05)


def test_allandosult_co2_egyezik_az_analitikussal():
    """N fő, állandó légcsere: c = c_k + N·G / V̇."""
    fk = allando_forgatokonyv(szemelyek=3, napok=1)
    ep = Epulet(fk, 1)
    for k in range(600):
        ep.lepes(k, np.zeros(4), np.full(4, 2))
    z = fk.zonak
    V_ossz = P.LEGHOZAM_FOKOZAT[2] / 3600.0 + P.INFILTRACIO_ACH * z.terfogat_m3 / 3600.0
    vart = P.CO2_KULSO + 3 * P.SZEMELY_CO2_M3S * 1e6 / V_ossz
    assert np.allclose(ep.co2, vart, rtol=0.01)


def test_energiamerleg_futesi_energia():
    fk = allando_forgatokonyv(napok=1)
    ep = Epulet(fk, 1)
    for k in range(120):
        ep.lepes(k, np.full(4, 100.0), np.zeros(4, dtype=int))
    # 2 óra teljes nyitás; a szelepmozgató 180 s-os időállandója miatt kicsivel kevesebb, mint 2 kW · 2 h
    assert np.all(ep.e_futes / 3.6e6 < 4.0) and np.all(ep.e_futes / 3.6e6 > 3.85)


def test_erzekelo_kvantalas_es_tartomany():
    fk = allando_forgatokonyv(napok=1)
    ep = Epulet(fk, 1, t_kezdeti=21.0)
    m = ep.meres(0)
    assert np.allclose(m.t_levego * 10, np.round(m.t_levego * 10))
    assert np.allclose(m.co2, np.round(m.co2))
    assert np.all(np.abs(m.t_levego - 21.0) < 1.0)
