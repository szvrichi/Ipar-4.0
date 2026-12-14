"""Műszerfal: a zónák mért hőmérséklete és CO2-szintje, az alapjel, a komfortsáv, valamint a
beavatkozók (szelep, ventilátor) állapota – zónánként egy oszlopban.

Élő mód (gördülő 24 órás ablak):   python muszerfal.py
Pillanatkép a szimulációs idő adott pontján, az előző 48 óráról:
    python muszerfal.py --mentes muszerfal.png --pillanatkep-nap 3.0
"""
from __future__ import annotations

import argparse
import json
import threading
from collections import defaultdict

import matplotlib

from klima import parameterek as P

ZONAK = ["Z1", "Z2", "Z3", "Z4"]
ZONANEV = {"Z1": "Z1 iroda", "Z2": "Z2 iroda", "Z3": "Z3 iroda", "Z4": "Z4 tárgyaló"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=P.BROKER_HOST)
    ap.add_argument("--port", type=int, default=P.BROKER_PORT)
    ap.add_argument("--mentes", default=None)
    ap.add_argument("--pillanatkep-nap", type=float, default=3.0, help="a pillanatkép szimulációs időpontja [nap]")
    ap.add_argument("--idokorlat", type=float, default=900.0)
    a = ap.parse_args()
    if a.mentes:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import paho.mqtt.client as mqtt

    zar = threading.Lock()
    d = defaultdict(lambda: defaultdict(list))
    kesz = threading.Event()
    hatar = a.pillanatkep_nap * P.LEPES_NAPONTA

    def on_connect(c, u, f, rc, p):
        c.subscribe([(f"{P.TEMA_ALAP}/zona/+/meres", 1), (f"{P.TEMA_ALAP}/zona/+/parancs", 1), (P.TEMA_SZIMULATOR, 1)])

    def on_message(c, u, m):
        if m.retain:
            return
        try:
            x = json.loads(m.payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return
        if m.topic == P.TEMA_SZIMULATOR:
            if x.get("allapot") == "VEGE":
                kesz.set()
            return
        z = x.get("zona")
        with zar:
            if m.topic.endswith("/meres"):
                if a.mentes and x["seq"] >= hatar:
                    kesz.set()
                    return
                d[z]["t_nap"].append(x["seq"] / P.LEPES_NAPONTA)
                d[z]["t"].append(x["homerseklet"]["ertek"])
                d[z]["co2"].append(x["co2"]["ertek"])
            else:
                if a.mentes and x["seq"] >= hatar:
                    return
                d[z]["p_nap"].append(x["seq"] / P.LEPES_NAPONTA)
                d[z]["szelep"].append(x["szelep_szazalek"])
                d[z]["fokozat"].append(x["ventilator_fokozat"])
                d[z]["alapjel"].append(x["alapjel_c"])

    kliens = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="muszerfal")
    kliens.on_connect = on_connect
    kliens.on_message = on_message
    kliens.connect(a.host, a.port, keepalive=10)
    kliens.loop_start()

    fig, ax = plt.subplots(4, 4, figsize=(13, 8.5), sharex="col", squeeze=False,
                           gridspec_kw={"height_ratios": [1.4, 1.2, 0.8, 0.7]})

    def rajzol(ablak_nap):
        with zar:
            for j, z in enumerate(ZONAK):
                for i in range(4):
                    ax[i, j].clear()
                    ax[i, j].grid(alpha=0.3)
                if not d[z]["t_nap"]:
                    continue
                v = max(d[z]["t_nap"])
                kezd = v - ablak_nap
                sel = lambda t, y: [(a_, b_) for a_, b_ in zip(t, y) if a_ >= kezd and b_ is not None]
                tt = sel(d[z]["t_nap"], d[z]["t"])
                ax[0, j].axhspan(P.T_KOMFORT_MIN, P.T_KOMFORT_MAX, color="#2a78d6", alpha=0.08, lw=0)
                ax[0, j].plot([p[0] for p in tt], [p[1] for p in tt], color="#2a78d6", lw=1.0, label="mért hőmérséklet")
                sp = sel(d[z]["p_nap"], d[z]["alapjel"])
                ax[0, j].step([p[0] for p in sp], [p[1] for p in sp], where="post", color="#52514e", lw=1.0, ls="--", label="alapjel")
                cc = sel(d[z]["t_nap"], d[z]["co2"])
                ax[1, j].plot([p[0] for p in cc], [p[1] for p in cc], color="#eb6834", lw=1.0)
                ax[1, j].axhline(P.CO2_KOMFORT_MAX, color="#0b0b0b", lw=0.8, ls=":")
                sz = sel(d[z]["p_nap"], d[z]["szelep"])
                ax[2, j].step([p[0] for p in sz], [p[1] for p in sz], where="post", color="#1baf7a", lw=0.9)
                fo = sel(d[z]["p_nap"], d[z]["fokozat"])
                ax[3, j].step([p[0] for p in fo], [p[1] for p in fo], where="post", color="#6250d6", lw=0.9)
                ax[0, j].set_title(ZONANEV[z], fontsize=10)
                ax[0, j].set_ylim(14, 26)
                ax[1, j].set_ylim(350, 1600)
                ax[2, j].set_ylim(-5, 105)
                ax[3, j].set_ylim(-0.3, 3.3)
                ax[3, j].set_yticks([0, 1, 2, 3])
                ax[3, j].set_xlabel("szimulációs idő [nap]")
            ax[0, 0].set_ylabel("hőmérséklet [°C]")
            ax[1, 0].set_ylabel("CO2 [ppm]")
            ax[2, 0].set_ylabel("szelep [%]")
            ax[3, 0].set_ylabel("ventilátor [fokozat]")
            ax[0, 0].legend(fontsize=7, loc="lower left")
        fig.tight_layout()

    if a.mentes:
        kesz.wait(timeout=a.idokorlat)
        rajzol(2.0)
        fig.savefig(a.mentes, dpi=180)
    else:
        plt.ion()
        while not kesz.is_set() and plt.fignum_exists(fig.number):
            rajzol(1.0)
            plt.pause(1.0)
        plt.ioff()
        plt.show()
    kliens.loop_stop()
    kliens.disconnect()


if __name__ == "__main__":
    main()
