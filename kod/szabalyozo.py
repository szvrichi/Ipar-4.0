"""A szabályozó MQTT-csomópontja (felügyeleti oldal).

Feliratkozik a zónák méréseire és a szimulátor ütemjelére. Amikor egy periódus minden elküldött
mérése megérkezett, a választott stratégiával (A vagy B) dönt, és zónánként parancsot publikál.
Sémahibás üzenetet nem dolgoz fel; az érzékelőhibát és a hiányzó mérést NaN-ként adja tovább a
stratégiának, amely ilyenkor tartalékviselkedésre vált.

Példa:  python szabalyozo.py --strategia B --alapjel 21.5 --co2-kuszob 800
A szimulátor VEGE üzenetére (vagy az időkorlát után) kiírja a döntési naplót és leáll.
"""
from __future__ import annotations

import argparse
import csv
import json
import threading
import time
from pathlib import Path

import numpy as np
import paho.mqtt.client as mqtt

from klima import parameterek as P
from klima.szabalyozok import letrehoz
from klima.uzenet import meres_olvas, parancs_kodol

ZONAK = ["Z1", "Z2", "Z3", "Z4"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=P.BROKER_HOST)
    ap.add_argument("--port", type=int, default=P.BROKER_PORT)
    ap.add_argument("--qos", type=int, choices=[0, 1, 2], default=1)
    ap.add_argument("--strategia", choices=["A", "B"], default="B")
    ap.add_argument("--alapjel", type=float, default=21.5)
    ap.add_argument("--hiszterezis", type=float, default=0.6, help="csak az A stratégiánál [K]")
    ap.add_argument("--fokozat", type=int, default=2, help="csak az A stratégiánál: munkaidei ventilátorfokozat")
    ap.add_argument("--co2-kuszob", type=float, default=800.0, help="csak a B stratégiánál [ppm]")
    ap.add_argument("--idokorlat", type=float, default=1800.0)
    ap.add_argument("--kimenet", default="eredmenyek/mqtt/proba")
    a = ap.parse_args()

    if a.strategia == "A":
        strat = letrehoz("A", len(ZONAK), alapjel=a.alapjel, hiszterezis=a.hiszterezis, fokozat=a.fokozat)
    else:
        strat = letrehoz("B", len(ZONAK), alapjel=a.alapjel, co2_kuszob=a.co2_kuszob)

    zar = threading.Lock()
    meresek: dict[int, dict[str, dict]] = {}
    utemek: dict[int, list] = {}
    kovetkezo = [0]
    vege = threading.Event()
    naplo, semahibak, erzekelohibak = [], [], []

    kliens = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="szabalyozo")

    def feldolgoz():
        """A sorban következő periódus(ok) feldolgozása, ha minden elküldött mérése megvan."""
        while True:
            k = kovetkezo[0]
            if k not in utemek or len(meresek.get(k, {})) < len(utemek[k]):
                return
            beerk = meresek.pop(k, {})
            utemek.pop(k)
            t = np.array([beerk[z]["homerseklet"]["ertek"] if z in beerk and beerk[z]["homerseklet"]["ertek"] is not None
                          else np.nan for z in ZONAK], dtype=float)
            c = np.array([beerk[z]["co2"]["ertek"] if z in beerk and beerk[z]["co2"]["ertek"] is not None
                          else np.nan for z in ZONAK], dtype=float)
            j = np.array([beerk[z]["jelenlet"] if z in beerk else False for z in ZONAK])
            for z in ZONAK:
                if z in beerk and "ERZEKELO_HIBA" in (beerk[z]["homerseklet"]["allapot"], beerk[z]["co2"]["allapot"]):
                    erzekelohibak.append((k, z))
            szelep, fokozat, sp = strat.lepes(k, t, c, j)
            for i, z in enumerate(ZONAK):
                kliens.publish(P.tema_parancs(z), parancs_kodol(z, k, time.time_ns(), szelep[i], int(fokozat[i]),
                                                                 strat.nev, sp[i]), qos=a.qos)
            naplo.append([k] + list(np.round(t, 2)) + list(np.round(c, 1)) + list(np.round(szelep, 1)) + list(fokozat))
            kovetkezo[0] += 1

    def on_connect(c, u, f, rc, p):
        c.subscribe([(f"{P.TEMA_ALAP}/zona/+/meres", a.qos), (f"{P.TEMA_ALAP}/szimulator/utem", a.qos),
                     (P.TEMA_SZIMULATOR, 1)])

    def on_message(c, u, msg):
        if msg.topic == P.TEMA_SZIMULATOR:
            try:
                if json.loads(msg.payload).get("allapot") == "VEGE" and not msg.retain:
                    vege.set()
            except (ValueError, AttributeError):
                pass
            return
        with zar:
            if msg.topic.endswith("/utem"):
                d = json.loads(msg.payload)
                utemek[d["seq"]] = d["zonak"]
            else:
                try:
                    d = meres_olvas(msg.payload)
                except ValueError as e:
                    semahibak.append(str(e))
                    return
                meresek.setdefault(d["seq"], {})[d["zona"]] = d
            feldolgoz()

    kliens.on_connect = on_connect
    kliens.on_message = on_message
    kliens.will_set(P.TEMA_SZABALYOZO, json.dumps({"allapot": "OFFLINE"}), qos=1, retain=True)
    kliens.connect(a.host, a.port, keepalive=10)
    kliens.loop_start()
    kliens.publish(P.TEMA_SZABALYOZO, json.dumps({"allapot": "FUT", "strategia": a.strategia}), qos=1, retain=True)
    vege.wait(timeout=a.idokorlat)
    time.sleep(0.2)
    kliens.publish(P.TEMA_SZABALYOZO, json.dumps({"allapot": "OFFLINE"}), qos=1, retain=True).wait_for_publish(5)
    kliens.loop_stop()
    kliens.disconnect()

    ki = Path(a.kimenet)
    ki.mkdir(parents=True, exist_ok=True)
    with open(ki / "szabalyozo_naplo.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["lepes"] + [f"t_{z}" for z in ZONAK] + [f"co2_{z}" for z in ZONAK]
                   + [f"szelep_{z}" for z in ZONAK] + [f"fokozat_{z}" for z in ZONAK])
        w.writerows(naplo)
    osszegzes = {"strategia": a.strategia, "feldolgozott_lepes": kovetkezo[0], "semahibak": semahibak,
                 "erzekelohibas_meres": len(erzekelohibak),
                 "erzekelohiba_elso_utolso": [erzekelohibak[0], erzekelohibak[-1]] if erzekelohibak else None}
    (ki / "szabalyozo_osszegzes.json").write_text(json.dumps(osszegzes, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(osszegzes, ensure_ascii=False))


if __name__ == "__main__":
    main()
