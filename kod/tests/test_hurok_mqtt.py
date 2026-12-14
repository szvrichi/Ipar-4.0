"""Integrációs teszt: a zárt hurok valódi Mosquitto-brókeren keresztül, összevetve a hálózat nélküli futással.

Ha nem fut bróker a 127.0.0.1:1883-on, a teszt kimarad.
"""
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from klima import kornyezet
from klima.futtato import futtat
from klima.halozat import HalozatiHibak

GY = Path(__file__).resolve().parents[1]
LEPES = 400


def broker():
    try:
        socket.create_connection(("127.0.0.1", 1883), timeout=0.5).close()
        return True
    except OSError:
        return False


@pytest.mark.skipif(not broker(), reason="nincs MQTT-bróker a 1883-as porton")
@pytest.mark.parametrize("strategia", ["A", "B"])
def test_mqtt_hurok_bitre_egyezik_a_referenciaval(tmp_path, strategia):
    sz = subprocess.Popen([sys.executable, "-X", "utf8", "szabalyozo.py", "--strategia", strategia, "--kimenet", str(tmp_path),
                           "--idokorlat", "120"], cwd=GY)
    time.sleep(1.5)
    sim = subprocess.run([sys.executable, "-X", "utf8", "szimulator.py", "--mag", "99", "--max-lepes", str(LEPES),
                          "--parancs-vesztes", "0.1", "--kesleltetes", "2", "--kimenet", str(tmp_path)],
                         cwd=GY, capture_output=True, text=True, timeout=120)
    assert sim.returncode == 0, sim.stdout + sim.stderr
    sz.wait(timeout=60)
    o = json.loads((tmp_path / "szimulator_osszegzes.json").read_text(encoding="utf-8"))
    assert o["hianyzo_parancs"] == 0 and o["semahibak"] == []
    _, rec, _ = futtat(kornyezet.letrehoz(99), strategia, hibak=HalozatiHibak(parancs_vesztes=0.1, kesleltetes_lepes=2))
    m = np.load(tmp_path / "szimulator_lefutas.npz")
    for kulcs in ("t_levego", "co2", "szelep", "fokozat"):
        assert np.array_equal(rec[kulcs][:LEPES], m[kulcs][:LEPES]), kulcs
