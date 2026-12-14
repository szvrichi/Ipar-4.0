"""A szabályozási stratégiák elvárt és megfigyelt viselkedése."""
import numpy as np

from klima import parameterek as P
from klima.szabalyozok import IdoprogramosTermosztat, IgenyvezereltSzabalyozo

HETFO_9 = 1 * P.LEPES_NAPONTA + 9 * 60       # hétfő 09:00
HETFO_2 = 1 * P.LEPES_NAPONTA + 2 * 60       # hétfő 02:00
HETFO_14 = 1 * P.LEPES_NAPONTA + 14 * 60
SZOMBAT_10 = 6 * P.LEPES_NAPONTA + 10 * 60
nan = np.array([np.nan])


def a1(x):
    return np.array([x], dtype=float)


def test_idoprogram_hiszterezis():
    s = IdoprogramosTermosztat(1, alapjel=21.0, hiszterezis=0.6)
    lepesek = [20.6, 20.8, 21.2, 21.4, 21.2, 20.8, 20.6]
    ki = [s.lepes(HETFO_9, a1(t), a1(600), a1(True))[0][0] for t in lepesek]
    assert ki == [100, 100, 100, 0, 0, 0, 100]


def test_idoprogram_ejszakai_csokkentes_es_szellozes():
    s = IdoprogramosTermosztat(1, alapjel=21.0, csokkentett=17.0, fokozat=2)
    _, fo, sp = s.lepes(HETFO_2, a1(18.0), a1(450), a1(False))
    assert sp[0] == 17.0 and fo[0] == 0
    _, fo, sp = s.lepes(HETFO_9, a1(18.0), a1(450), a1(False))
    assert sp[0] == 21.0 and fo[0] == 2            # az időprogram nem nézi, van-e valaki


def test_igenyvezerelt_alapjel_jelenlet_szerint():
    s = IgenyvezereltSzabalyozo(1, alapjel=21.5, keszenlet=19.0, ejszakai=16.0)
    assert s.lepes(HETFO_14, a1(20.0), a1(500), a1(False))[2][0] == 19.0    # munkaidő, üres: készenlét
    assert s.lepes(HETFO_14 + 1, a1(20.0), a1(500), a1(True))[2][0] == 21.5  # jelenlét: komfort
    assert s.lepes(HETFO_14 + 15, a1(20.0), a1(500), a1(False))[2][0] == 21.5  # tartási idő alatt marad
    assert s.lepes(HETFO_14 + 30, a1(20.0), a1(500), a1(False))[2][0] == 19.0  # utána visszaáll
    assert s.lepes(SZOMBAT_10, a1(17.0), a1(450), a1(False))[2][0] == 16.0


def test_optimalis_inditas_hidegebb_zonaban_korabban_kezd():
    meleg, hideg = IgenyvezereltSzabalyozo(1, felfutes_k_per_h=1.5), IgenyvezereltSzabalyozo(1, felfutes_k_per_h=1.5)
    k_5 = 1 * P.LEPES_NAPONTA + 5 * 60
    assert meleg.lepes(k_5, a1(20.5), a1(450), a1(False))[2][0] == 16.0      # 1 K hiány → 6:50-kor kezd
    assert hideg.lepes(k_5, a1(16.5), a1(450), a1(False))[2][0] == 21.5      # 5 K hiány → 4:10-kor kezd


def test_igenyvezerelt_szellozes_co2_szerint_hiszterezissel():
    s = IgenyvezereltSzabalyozo(1, co2_kuszob=800.0)
    fok = [s.lepes(HETFO_9 + i, a1(21.5), a1(c), a1(True))[1][0] for i, c in enumerate([600, 850, 1050, 960, 940, 780, 740])]
    # 960 ppm: a 3. fokozat marad (csak 950 alatt lép vissza); 780: a 2. marad (750 alatt lép vissza)
    assert fok == [1, 2, 3, 3, 2, 2, 1]


def test_co2_erzekelohiba_tartalek_szellozes():
    s = IgenyvezereltSzabalyozo(1)
    assert s.lepes(HETFO_9, a1(21.5), nan, a1(True))[1][0] == 2
    assert s.lepes(HETFO_2, a1(17.0), nan, a1(False))[1][0] == 0


def test_elveszett_co2_meres_nem_kapcsol_tartalekra():
    s = IgenyvezereltSzabalyozo(1, co2_kuszob=800.0)
    assert s.lepes(HETFO_9, a1(21.5), a1(1050), a1(True))[1][0] == 3
    assert s.lepes(HETFO_9 + 1, a1(21.5), nan, a1(True))[1][0] == 3         # 1 perc hiány: tartja az utolsó értéket
    for i in range(2, 12):
        s.lepes(HETFO_9 + i, a1(21.5), nan, a1(True))
    assert s.lepes(HETFO_9 + 12, a1(21.5), nan, a1(True))[1][0] == 2        # 10 perc után tartalék időprogram


def test_pi_kimenet_korlatos_es_lepcsos():
    s = IgenyvezereltSzabalyozo(1, alapjel=21.5)
    for i in range(200):
        sz, _, _ = s.lepes(HETFO_9 + i, a1(15.0), a1(500), a1(True))
        assert 0.0 <= sz[0] <= 100.0 and sz[0] % 5 == 0
    assert sz[0] == 100.0 and s.integral[0] <= 100.0
    # nagy túllövésnél gyorsan zár (anti-windup: az integrál nem halmozódott fel 100 fölé)
    for i in range(5):
        sz, _, _ = s.lepes(HETFO_9 + 200 + i, a1(23.5), a1(500), a1(True))
    assert sz[0] == 0.0
