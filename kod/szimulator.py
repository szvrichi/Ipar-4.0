"""A fizikai oldal MQTT-csomópontja: a zónák szimulációja, az érzékelők és a beavatkozók.

Lépésszinkron működés: minden 60 s-os periódusban publikálja a zónák mérését és egy ütemjelet,
majd megvárja a szabályozó parancsait, és csak utána lép tovább. Így a hálózaton át futó zárt hurok
determinisztikus, és bitre összevethető a hálózat nélküli futtatással (klima/futtato.py).

Példa:
  python szimulator.py --kimenet eredmenyek/mqtt/proba
  python szimulator.py --parancs-vesztes 0.2 --kesleltetes 5 --kieses 3.40:3.48 --erzekelo-hiba Z2:co2:2.3:2.6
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

from klima import mutatok
from klima import parameterek as P
from klima.epulet import Epulet
from klima.futtato import erzekelo_hiba_maszk, parancs_kerekites
from klima.halozat import Csatorna, HalozatiHibak
from klima.kornyezet import KIERTEKELES_KEZDETE, letrehoz
from klima.mutatok import Naplo
from klima.uzenet import meres_kodol, parancs_olvas


def nap_lepes(s: str) -> int:
    return int(round(float(s) * P.LEPES_NAPONTA))


def hibak_ertelmez(a, zonanevek):
    kiesesek = [tuple(nap_lepes(x) for x in s.split(":")) for s in a.kieses]
    erz = []
    for s in a.erzekelo_hiba:
        zona, menny, kezd, veg = s.split(":")
        erz.append((zonanevek.index(zona), menny, nap_lepes(kezd), nap_lepes(veg)))
    h = HalozatiHibak(meres_vesztes=a.meres_vesztes, parancs_vesztes=a.parancs_vesztes,
                      kesleltetes_lepes=a.kesleltetes, kiesesek=kiesesek, watchdog_lepes=a.watchdog)
    return h, erz


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=P.BROKER_HOST)
    ap.add_argument("--port", type=int, default=P.BROKER_PORT)
    ap.add_argument("--mag", type=int, default=2026, help="a forgatókönyv (időjárás, jelenlét) magja")
    ap.add_argument("--qos", type=int, choices=[0, 1, 2], default=1)
    ap.add_argument("--meres-vesztes", type=float, default=0.0)
    ap.add_argument("--parancs-vesztes", type=float, default=0.0)
    ap.add_argument("--kesleltetes", type=int, default=0, help="parancskésleltetés [periódus = perc]")
    ap.add_argument("--kieses", action="append", default=[], help="KEZD_NAP:VEG_NAP – teljes kommunikációs kiesés")
    ap.add_argument("--erzekelo-hiba", action="append", default=[], help="ZONA:homerseklet|co2:KEZD_NAP:VEG_NAP")
    ap.add_argument("--watchdog", type=int, default=10, help="a beavatkozó watchdogja [periódus]")
    ap.add_argument("--varakozas-s", type=float, default=2.0, help="parancsra várás egy lépésben [valós s]")
    ap.add_argument("--max-lepes", type=int, default=None, help="rövidített futás (tesztekhez)")
    ap.add_argument("--kimenet", default="eredmenyek/mqtt/proba")
    a = ap.parse_args()

    fk = letrehoz(a.mag)
    nevek = fk.zonak.nevek
    n = len(nevek)
    hibak, erz = hibak_ertelmez(a, nevek)
    ep = Epulet(fk, fk.mag)
    cs = Csatorna(n, hibak)
    mt, mc = erzekelo_hiba_maszk(fk, erz)

    zar = threading.Condition()
    beerkezett: dict[int, dict[str, dict]] = {}
    semahibak = []

    def on_connect(c, u, f, rc, p):
        c.subscribe(f"{P.TEMA_ALAP}/zona/+/parancs", a.qos)

    def on_message(c, u, msg):
        t_be = time.perf_counter_ns()
        try:
            d = parancs_olvas(msg.payload)
        except ValueError as e:
            semahibak.append(str(e))
            return
        with zar:
            d["_t_be"] = t_be
            beerkezett.setdefault(d["seq"], {})[d["zona"]] = d
            zar.notify_all()

    kliens = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="szimulator")
    kliens.on_connect = on_connect
    kliens.on_message = on_message
    kliens.will_set(P.TEMA_SZIMULATOR, json.dumps({"allapot": "OFFLINE"}), qos=1, retain=True)
    kliens.connect(a.host, a.port, keepalive=10)
    kliens.loop_start()
    time.sleep(0.5)
    kliens.publish(P.TEMA_SZIMULATOR, json.dumps({"allapot": "FUT", "mag": a.mag, "zonak": nevek}), qos=1, retain=True)

    T = fk.lepesek if a.max_lepes is None else min(a.max_lepes, fk.lepesek)
    rec = {k: np.zeros((T, n)) for k in ("t_levego", "co2", "szelep", "fokozat", "parancs_szelep", "parancs_fokozat")}
    korut_ms, hianyzo_parancs = [], 0
    kezdet = time.perf_counter()
    e0f, e0v = np.zeros(n), np.zeros(n)
    for k in range(T):
        if k == KIERTEKELES_KEZDETE:
            e0f, e0v = ep.e_futes.copy(), ep.e_ventilator.copy()
        m = ep.meres(k)
        atjut = cs.meres_atvitel(k)
        t0 = time.perf_counter_ns()
        kuldott = []
        for z in range(n):
            if atjut[z]:
                kliens.publish(P.tema_meres(nevek[z]), meres_kodol(
                    nevek[z], k, time.time_ns(), None if mt[k, z] else m.t_levego[z],
                    None if mc[k, z] else m.co2[z], m.jelenlet[z]), qos=a.qos)
                kuldott.append(nevek[z])
        kliens.publish(f"{P.TEMA_ALAP}/szimulator/utem", json.dumps({"seq": k, "zonak": kuldott}), qos=a.qos)
        with zar:
            zar.wait_for(lambda: len(beerkezett.get(k, {})) >= n, timeout=a.varakozas_s)
            parancsok = beerkezett.pop(k, {})
        if len(parancsok) == n:
            korut_ms.append((max(d["_t_be"] for d in parancsok.values()) - t0) / 1e6)
        hianyzo_parancs += n - len(parancsok)
        megerkezett = np.array([nv in parancsok for nv in nevek])
        sz = np.array([parancsok[nv]["szelep_szazalek"] if nv in parancsok else 0.0 for nv in nevek])
        fo = np.array([parancsok[nv]["ventilator_fokozat"] if nv in parancsok else 0 for nv in nevek])
        sz, fo = parancs_kerekites(sz, fo)
        sz_ki, fo_ki = cs.parancs_atvitel(k, sz, fo, megerkezett, t_helyi=m.t_levego)
        rec["t_levego"][k], rec["co2"][k] = ep.t_levego, ep.co2
        rec["szelep"][k], rec["fokozat"][k] = sz_ki, fo_ki
        rec["parancs_szelep"][k], rec["parancs_fokozat"][k] = sz, fo
        ep.lepes(k, sz_ki, fo_ki)
    eltelt = time.perf_counter() - kezdet
    kliens.publish(P.TEMA_SZIMULATOR, json.dumps({"allapot": "VEGE", "lepesek": T}), qos=1, retain=False).wait_for_publish(5)
    time.sleep(0.3)
    kliens.publish(P.TEMA_SZIMULATOR, json.dumps({"allapot": "OFFLINE"}), qos=1, retain=True).wait_for_publish(5)
    kliens.loop_stop()
    kliens.disconnect()

    s = slice(KIERTEKELES_KEZDETE, T)
    naplo = Naplo(rec["t_levego"][s], rec["co2"][s], fk.szemelyek[s], rec["szelep"][s], rec["fokozat"][s],
                  np.zeros_like(rec["szelep"][s]), (ep.e_futes - e0f) / 3.6e6, (ep.e_ventilator - e0v) / 3.6e6,
                  fk.zonak.terulet_m2)
    zm = mutatok.zonamutatok(naplo)
    ki = Path(a.kimenet)
    ki.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(ki / "szimulator_lefutas.npz", **rec)
    with open(ki / "esemenyek.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["lepes", "nap", "zona", "esemeny"])
        for k, z, e in cs.esemenyek:
            w.writerow([k, round(k / P.LEPES_NAPONTA, 3), nevek[z], e])
    kr = np.array(korut_ms) if korut_ms else np.array([np.nan])
    osszegzes = {
        "mag": a.mag, "qos": a.qos, "lepesek": T, "eltelt_s": round(eltelt, 2),
        "hibak": {"meres_vesztes": a.meres_vesztes, "parancs_vesztes": a.parancs_vesztes, "kesleltetes": a.kesleltetes,
                  "kieses": a.kieses, "erzekelo_hiba": a.erzekelo_hiba, "watchdog": a.watchdog},
        "korut_ms": {"p50": float(np.nanpercentile(kr, 50)), "p95": float(np.nanpercentile(kr, 95)),
                     "p99": float(np.nanpercentile(kr, 99)), "max": float(np.nanmax(kr))},
        "hianyzo_parancs": int(hianyzo_parancs), "semahibak": semahibak,
        "watchdog_esemenyek": sum(1 for _, _, e in cs.esemenyek if e == "WATCHDOG_TARTALEK"),
        "zonak": {nv: {kk: float(v[i]) for kk, v in zm.items()} for i, nv in enumerate(nevek)},
    }
    (ki / "szimulator_osszegzes.json").write_text(json.dumps(osszegzes, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: osszegzes[k] for k in ("lepesek", "eltelt_s", "korut_ms", "hianyzo_parancs", "watchdog_esemenyek")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
