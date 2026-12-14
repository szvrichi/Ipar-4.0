"""A csatorna hibamodellje, a beavatkozó watchdogja és az üzenetsémák."""
import json

import numpy as np
import pytest

from klima import mutatok
from klima.halozat import Csatorna, HalozatiHibak
from klima.uzenet import meres_kodol, meres_olvas, parancs_kodol, parancs_olvas


def test_kesleltetes_pontosan_d_lepes():
    cs = Csatorna(1, HalozatiHibak(kesleltetes_lepes=3, watchdog_lepes=100))
    ki = [cs.parancs_atvitel(k, [10.0 * k], [0])[0][0] for k in range(6)]
    assert ki == [0.0, 0.0, 0.0, 0.0, 10.0, 20.0]


def test_parancsvesztesnel_az_utolso_parancs_marad():
    cs = Csatorna(1, HalozatiHibak(parancs_vesztes=1.0, watchdog_lepes=100))
    cs.szelep[:] = 40.0
    assert cs.parancs_atvitel(0, [90.0], [3])[0][0] == 40.0


def test_watchdog_tartalek_es_helyreallas():
    cs = Csatorna(1, HalozatiHibak(kiesesek=[(5, 30)], watchdog_lepes=10, tartalek_mod="fix", tartalek_szelep=30.0,
                                   tartalek_fokozat=1))
    ki = [cs.parancs_atvitel(k, [70.0], [2]) for k in range(40)]
    assert ki[14][0][0] == 70.0                    # 10 periódusig az utolsó parancs érvényes
    assert ki[15][0][0] == 30.0 and ki[15][1][0] == 1   # utána biztonságos állapot
    assert ki[30][0][0] == 70.0                    # a kommunikáció visszatérésével helyreáll
    assert [e[2] for e in cs.esemenyek] == ["WATCHDOG_TARTALEK", "PARANCS_HELYREALLT"]


def test_helyi_tartalek_termosztat():
    """Tartalék üzemben a beavatkozó a saját hőmérőjével 20–21 °C között kétállásúan szabályoz."""
    cs = Csatorna(1, HalozatiHibak(kiesesek=[(0, 100)], watchdog_lepes=2))
    t = [21.5, 21.5, 21.5, 21.5, 19.8, 20.5, 20.9, 21.2, 20.5]
    ki = [cs.parancs_atvitel(k, [70.0], [2], t_helyi=[tt]) for k, tt in enumerate(t)]
    assert [x[0][0] for x in ki] == [0.0, 0.0, 0.0, 0.0, 100.0, 100.0, 100.0, 0.0, 0.0]
    assert all(x[1][0] == 1 for x in ki[3:])


def test_meres_uzenet_oda_vissza_es_erzekelohiba():
    d = meres_olvas(meres_kodol("Z1", 7, 123, 21.34, 812.0, True))
    assert d["homerseklet"] == {"ertek": 21.34, "egyseg": "°C", "u": 0.3, "allapot": "OK"}
    assert d["co2"]["u"] == pytest.approx(30 + 0.03 * 812, abs=0.1)
    d = meres_olvas(meres_kodol("Z1", 7, 123, 21.3, None, False))
    assert d["co2"]["ertek"] is None and d["co2"]["allapot"] == "ERZEKELO_HIBA"


@pytest.mark.parametrize("modosit", [
    lambda d: d["homerseklet"].update(egyseg="K"),
    lambda d: d["homerseklet"].update(ertek=85.0),
    lambda d: d["co2"].update(ertek=-5.0),
    lambda d: d.pop("seq"),
    lambda d: d.update(sema="mas"),
])
def test_hibas_meres_elutasitva(modosit):
    d = json.loads(meres_kodol("Z1", 7, 123, 21.3, 700.0, True))
    modosit(d)
    with pytest.raises(ValueError):
        meres_olvas(json.dumps(d).encode())


@pytest.mark.parametrize("szelep,fokozat", [(120.0, 1), (50.0, 4), (-1.0, 0)])
def test_hibas_parancs_elutasitva(szelep, fokozat):
    d = json.loads(parancs_kodol("Z1", 1, 0, 50.0, 1, "B", 21.5))
    d.update(szelep_szazalek=szelep, ventilator_fokozat=fokozat)
    with pytest.raises(ValueError):
        parancs_olvas(json.dumps(d).encode())


def test_komfortmutatok_kezi_peldan():
    T = 10
    nap = mutatok.Naplo(t_levego=np.array([[19.0], [19.5], [21], [21], [25], [21], [21], [21], [19], [21]]),
                        co2=np.full((T, 1), 900.0), szemelyek=np.array([[2], [2], [2], [0], [1], [1], [1], [1], [0], [1]]),
                        szelep=np.array([[0], [100], [100], [0], [0], [0], [50], [50], [0], [0]], float),
                        fokozat=np.array([[1], [1], [2], [2], [2], [1], [1], [1], [1], [1]]),
                        alapjel=np.full((T, 1), 21.0), e_futes_kwh=np.array([1.0]), e_vent_kwh=np.array([0.1]),
                        terulet_m2=np.array([10.0]))
    m = mutatok.zonamutatok(nap)
    assert m["hideg_perc"][0] == 2 and m["homerseklet_perc"][0] == 3     # a 9. percben nincs jelen senki
    assert m["homerseklet_szemelyora"][0] == pytest.approx((2 + 2 + 1) / 60)
    assert m["szelep_kapcsolas"][0] == 4 and m["fokozat_kapcsolas"][0] == 2
