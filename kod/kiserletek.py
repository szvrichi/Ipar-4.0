"""A zárt MQTT-hurok kísérletei saját Mosquitto-példánnyal (1885-ös port).

  K1  A stratégia (időprogram) MQTT-n, QoS 1 – összevetés a hálózat nélküli referenciával
  K2  B stratégia (igényvezérelt) MQTT-n, QoS 1 – összevetés + műszerfal-pillanatkép
  K3  B stratégia hibainjektálással: 5% mérés- és 20% parancsvesztés, 5 perc késleltetés,
      2 órás teljes kiesés szerda hajnalban, CO2-érzékelőhiba, 3 sémahibás üzenet
  K4  B stratégia QoS 0-val – a körülfordulási idő összevetése

Futtatás:  python kiserletek.py     (kb. 3 perc)
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import paho.mqtt.client as mqtt

from klima import kornyezet
from klima import parameterek as P
from klima.futtato import futtat
from klima.halozat import HalozatiHibak

GY = Path(__file__).resolve().parent
PORT = 1885


def mosquitto() -> str:
    for j in (shutil.which("mosquitto"), r"C:\Program Files\mosquitto\mosquitto.exe", "/usr/sbin/mosquitto"):
        if j and Path(j).exists():
            return j
    raise SystemExit("a mosquitto nem található")


def py(*args, **kw):
    return subprocess.Popen([sys.executable, "-X", "utf8", *map(str, args)], cwd=GY, **kw)


def referencia(mappa: Path, strategia: str, param: dict) -> dict:
    """Az MQTT-futás bitre pontos összevetése a hálózat nélküli futtatással."""
    o = json.loads((mappa / "szimulator_osszegzes.json").read_text(encoding="utf-8"))
    h = o["hibak"]
    fk = kornyezet.letrehoz(o["mag"])
    nap = lambda s: int(round(float(s) * P.LEPES_NAPONTA))
    hibak = HalozatiHibak(meres_vesztes=h["meres_vesztes"], parancs_vesztes=h["parancs_vesztes"],
                          kesleltetes_lepes=h["kesleltetes"], watchdog_lepes=h["watchdog"],
                          kiesesek=[tuple(nap(x) for x in s.split(":")) for s in h["kieses"]])
    erz = [(fk.zonak.nevek.index(s.split(":")[0]), s.split(":")[1], nap(s.split(":")[2]), nap(s.split(":")[3]))
           for s in h["erzekelo_hiba"]]
    _, rec, _ = futtat(fk, strategia, param, hibak=hibak, erzekelo_hibak=erz)
    m = np.load(mappa / "szimulator_lefutas.npz")
    return {k: bool(np.array_equal(rec[k], m[k])) for k in ("t_levego", "co2", "szelep", "fokozat")}


def semahibak_injektalasa():
    time.sleep(6.0)
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="hibainjektor")
    c.connect(P.BROKER_HOST, PORT)
    c.loop_start()
    rossz = [b"{nem json",
             json.dumps({"sema": "hvac.meres.v1", "zona": "Z1", "seq": 10**8, "t_pub_ns": 0, "jelenlet": True,
                         "homerseklet": {"ertek": 21.0, "egyseg": "K", "u": 0.3, "allapot": "OK"},
                         "co2": {"ertek": 600, "egyseg": "ppm", "u": 48, "allapot": "OK"}}).encode(),
             json.dumps({"sema": "hvac.meres.v1", "zona": "Z1", "seq": 10**8 + 1, "t_pub_ns": 0, "jelenlet": True,
                         "homerseklet": {"ertek": 85.0, "egyseg": "°C", "u": 0.3, "allapot": "OK"},
                         "co2": {"ertek": 600, "egyseg": "ppm", "u": 48, "allapot": "OK"}}).encode()]
    for r in rossz:
        c.publish(P.tema_meres("Z1"), r, qos=1).wait_for_publish(5)
    c.loop_stop()
    c.disconnect()


def eset(nev, strategia, param_cli, sim_args, muszerfal=False, beavatkozas=None, qos=1):
    ki = GY / "eredmenyek" / "mqtt" / nev
    if ki.exists():
        shutil.rmtree(ki)
    ki.mkdir(parents=True)
    sz = py("szabalyozo.py", "--port", PORT, "--qos", qos, "--strategia", strategia, *param_cli, "--kimenet", ki,
            stdout=open(ki / "szabalyozo.log", "w", encoding="utf-8"), stderr=subprocess.STDOUT)
    mf = None
    if muszerfal:
        mf = py("muszerfal.py", "--port", PORT, "--mentes", ki / "muszerfal.png", "--pillanatkep-nap", 3.0,
                stdout=open(ki / "muszerfal.log", "w", encoding="utf-8"), stderr=subprocess.STDOUT)
    time.sleep(6.0 if muszerfal else 2.0)
    sim = py("szimulator.py", "--port", PORT, "--qos", qos, "--kimenet", ki, *sim_args,
             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    if beavatkozas:
        beavatkozas()
    kimenet, _ = sim.communicate()
    sz.wait(timeout=120)
    if mf:
        mf.wait(timeout=120)
    (ki / "szimulator.log").write_text(kimenet, encoding="utf-8")
    print(f"[{nev}] {kimenet.strip().splitlines()[-1]}")
    o = json.loads((ki / "szimulator_osszegzes.json").read_text(encoding="utf-8"))
    o["szabalyozo"] = json.loads((ki / "szabalyozo_osszegzes.json").read_text(encoding="utf-8"))
    return o


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csak", default="1234")
    a = ap.parse_args()
    (GY / "eredmenyek" / "mqtt").mkdir(parents=True, exist_ok=True)
    log = open(GY / "eredmenyek" / "mqtt" / "mosquitto.log", "w", encoding="utf-8")
    broker = subprocess.Popen([mosquitto(), "-c", str(GY / "mosquitto" / "mosquitto.conf")], stdout=log, stderr=subprocess.STDOUT)
    time.sleep(1.0)
    utv = GY / "eredmenyek" / "mqtt" / "kiserletek_osszegzes.json"
    er = json.loads(utv.read_text(encoding="utf-8")) if utv.exists() else {}
    pA = {"alapjel": 21.5, "hiszterezis": 0.6, "fokozat": 2}
    pB = {"alapjel": 21.5, "co2_kuszob": 800.0}
    try:
        if "1" in a.csak:
            o = eset("K1_A", "A", [], [])
            o["referencia"] = referencia(GY / "eredmenyek" / "mqtt" / "K1_A", "A", pA)
            er["K1_A"] = o
        if "2" in a.csak:
            o = eset("K2_B", "B", [], [], muszerfal=True)
            o["referencia"] = referencia(GY / "eredmenyek" / "mqtt" / "K2_B", "B", pB)
            er["K2_B"] = o
        if "3" in a.csak:
            o = eset("K3_B_hibak", "B", [], ["--meres-vesztes", 0.05, "--parancs-vesztes", 0.2, "--kesleltetes", 5,
                                             "--kieses", "3.208:3.292", "--erzekelo-hiba", "Z2:co2:2.3:2.6"],
                     beavatkozas=semahibak_injektalasa)
            o["referencia"] = referencia(GY / "eredmenyek" / "mqtt" / "K3_B_hibak", "B", pB)
            er["K3_B_hibak"] = o
        if "4" in a.csak:
            o = eset("K4_B_qos0", "B", [], [], qos=0)
            o["referencia"] = referencia(GY / "eredmenyek" / "mqtt" / "K4_B_qos0", "B", pB)
            er["K4_B_qos0"] = o
    finally:
        broker.terminate()
        broker.wait(timeout=10)
    utv.write_text(json.dumps(er, indent=2, ensure_ascii=False), encoding="utf-8")
    for k, v in er.items():
        print(k, "referencia:", v["referencia"], "körút p50/p99 [ms]:", round(v["korut_ms"]["p50"], 2), round(v["korut_ms"]["p99"], 2))


if __name__ == "__main__":
    main()
