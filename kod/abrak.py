"""A dolgozat ábrái a mérési eredményekből (szürkeárnyalatban is megkülönböztethető jelölésekkel).

Futtatás (a monte_carlo.py, gazdasag.py és kiserletek.py után):  python abrak.py
Kimenet:  ../dolgozat/abrak/*.png
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import FuncFormatter

from klima import kornyezet
from klima import parameterek as P
from klima.futtato import futtat

GY = Path(__file__).resolve().parent
ER = GY / "eredmenyek"
KI = GY.parent / "dolgozat" / "abrak"
MAG = 2026

KEK, NARANCS, ZOLD, LILA = "#2a78d6", "#eb6834", "#1baf7a", "#6250d6"
INK, INK2, RACS = "#0b0b0b", "#52514e", "#d9d8d4"
STR = {"A": dict(color=KEK, marker="s", ls="-", nev="A: időprogramos termosztát"),
       "B": dict(color=NARANCS, marker="o", ls="--", nev="B: igényvezérelt szabályozás")}
plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"], "font.size": 9,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": RACS, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "legend.frameon": False, "savefig.dpi": 220, "hatch.color": "#8f8e8a",
})
SZ = 6.3
VESSZO = FuncFormatter(lambda x, _: f"{x:g}".replace(".", ","))


def vesszo(*axs, x=True, y=True):
    for ax in axs:
        if x:
            ax.xaxis.set_major_formatter(VESSZO)
        if y:
            ax.yaxis.set_major_formatter(VESSZO)


def ment(fig, nev):
    KI.mkdir(parents=True, exist_ok=True)
    fig.savefig(KI / nev, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("  ->", nev)


def doboz(ax, x, y, w, h, cim, alcim, kitoltes="white", minta=None):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.06", fc=kitoltes, ec=INK,
                                lw=1.0, hatch=minta))
    bb = dict(boxstyle="round,pad=0.1", fc="white", ec="none") if minta else None
    ax.text(x + w / 2, y + h / 2 + 0.08, cim, ha="center", va="center", fontsize=8.3, bbox=bb)
    ax.text(x + w / 2, y + 0.13, alcim, ha="center", va="center", fontsize=6.8, color=INK2, style="italic", bbox=bb)


def nyil(ax, a, b, ls="-", txt=None, d=(0, 0.1), **kw):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.0, ls=ls, shrinkA=1, shrinkB=1))
    if txt:
        ax.text((a[0] + b[0]) / 2 + d[0], (a[1] + b[1]) / 2 + d[1], txt, ha="center", fontsize=6.8, color=INK2, **kw)


# ------------------------------------------------------------------------------------------------
def abra_cps():
    """Rétegzett nézet: fizikai réteg – jelátalakítók – kommunikáció – logika – ember."""
    fig, ax = plt.subplots(figsize=(SZ, 4.4))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 7.8)
    ax.axis("off")
    retegek = [(0.2, "fizikai réteg"), (1.75, "jelátalakítók"), (3.3, "kommunikáció"), (4.85, "logika"), (6.25, "ember")]
    for y, t in retegek:
        ax.text(0.05, y + 0.55, t, fontsize=7.5, color=INK2, rotation=90, va="center", ha="left", style="italic")
    ax.add_patch(plt.Rectangle((0.45, 0.1), 9.4, 7.35, fill=False, ls="--", lw=1.1, ec=INK))
    ax.text(9.85, 7.5, "rendszerhatár", ha="right", va="bottom", fontsize=7.5, style="italic")
    F = "#ecebe7"
    doboz(ax, 0.7, 0.3, 2.6, 1.1, "4 zóna levegője\nés szerkezete", "fizikai (RC-modell)", F)
    doboz(ax, 3.6, 0.3, 2.4, 1.1, "radiátor, légkezelő\nhővisszanyerővel", "fizikai", F)
    doboz(ax, 6.3, 0.3, 3.3, 1.1, "jelenlévő személyek", "fizikai: hő- és CO2-forrás", F)
    doboz(ax, 0.7, 1.85, 2.6, 1.1, "hőmérő, NDIR CO2,\nPIR jelenlét", "jelátalakító", "#f6f6f4", "////")
    doboz(ax, 3.6, 1.85, 2.4, 1.1, "szelepmozgató,\nventilátor-fokozat", "jelátalakító", "#f6f6f4", "////")
    doboz(ax, 0.7, 3.4, 8.9, 1.05, "Mosquitto közvetítő – mérés-, ütem- és parancstémák", "logikai")
    doboz(ax, 0.7, 4.95, 2.6, 1.05, "szimulátor-\ncsomópont", "logikai (peremeszköz)")
    doboz(ax, 3.6, 4.95, 2.4, 1.05, "szabályozó\n(A vagy B)", "logikai")
    doboz(ax, 6.3, 4.95, 3.3, 1.05, "műszerfal, napló,\nwatchdog-események", "logikai")
    doboz(ax, 6.3, 6.3, 3.3, 0.95, "üzemeltető", "emberi: alapjel, időprogram", "#f6f6f4", "....")
    doboz(ax, 0.7, 6.3, 5.3, 0.95, "a zónák használói", "emberi: komfortigény, jelenlét", "#f6f6f4", "....")
    nyil(ax, (2.0, 1.4), (2.0, 1.85), txt="T, CO2", d=(0.45, -0.07))
    nyil(ax, (4.8, 1.85), (4.8, 1.4), txt="hő, légcsere", d=(0.6, -0.07))
    nyil(ax, (2.0, 2.95), (2.0, 3.4))
    nyil(ax, (4.8, 3.4), (4.8, 2.95))
    nyil(ax, (2.0, 4.45), (2.0, 4.95), ls="-")
    nyil(ax, (3.0, 4.95), (3.0, 4.45), ls="-")
    nyil(ax, (4.3, 4.45), (4.3, 4.95), txt="mérés", d=(-0.4, -0.07))
    nyil(ax, (5.3, 4.95), (5.3, 4.45), ls="--", txt="parancs", d=(0.5, -0.07))
    nyil(ax, (7.9, 4.45), (7.9, 4.95))
    nyil(ax, (7.9, 6.0), (7.9, 6.3))
    nyil(ax, (6.3, 6.5), (5.4, 6.0), ls="--")
    ax.text(6.05, 6.05, "beállítás", fontsize=6.8, color=INK2, ha="left")
    nyil(ax, (6.3, 0.85), (6.0, 0.85))
    ax.text(10.9, 1.2, "időjárás:\nkülső hőmérséklet,\nnapsugárzás", ha="center", fontsize=7, color=INK2,
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=INK2, lw=0.6, ls=":"))
    ax.text(10.9, 5.5, "energiaszolgáltató,\nlétesítménygazdálkodás\n(CAFM)", ha="center", fontsize=7, color=INK2,
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=INK2, lw=0.6, ls=":"))
    nyil(ax, (10.0, 1.0), (9.6, 0.85), ls=":")
    nyil(ax, (9.95, 5.4), (9.6, 5.4), ls=":")
    ax.text(6.0, -0.2, "─ információ    – – döntés / parancs    ··· fizikai hatás, külső kapcsolat", ha="center", fontsize=7.3, color=INK2)
    ment(fig, "01_cps_retegek.png")


def abra_hurok():
    """Egy 60 s-os periódus üzenetváltása (szekvenciadiagram)."""
    fig, ax = plt.subplots(figsize=(SZ, 3.3))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 6.4)
    ax.axis("off")
    oszlop = {"szimulátor": 1.6, "Mosquitto": 6.0, "szabályozó": 10.4}
    for nev, x in oszlop.items():
        ax.add_patch(FancyBboxPatch((x - 1.0, 5.6), 2.0, 0.6, boxstyle="round,pad=0.02", fc="white", ec=INK))
        ax.text(x, 5.9, nev, ha="center", va="center", fontsize=8.5)
        ax.plot([x, x], [0.2, 5.6], color=INK2, lw=0.8, ls=(0, (4, 3)))
    sorok = [
        (5.1, "szimulátor", "Mosquitto", ".../Z1…Z4/meres (QoS 1)", "-"),
        (4.6, "szimulátor", "Mosquitto", ".../utem {seq, zónák}", "-"),
        (4.1, "Mosquitto", "szabályozó", "mérések + ütem", "-"),
        (3.2, "szabályozó", "Mosquitto", ".../Z1…Z4/parancs (QoS 1)", "--"),
        (2.7, "Mosquitto", "szimulátor", "parancsok", "--"),
    ]
    for y, a, b, t, ls in sorok:
        xa, xb = oszlop[a], oszlop[b]
        ax.annotate("", xy=(xb, y), xytext=(xa, y), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.0, ls=ls))
        ax.text((xa + xb) / 2, y + 0.08, t, ha="center", fontsize=6.2, family="monospace")
    ax.text(10.55, 3.65, "döntés: A vagy B\nstratégia (4 zóna)", fontsize=7, color=INK2, va="center")
    ax.text(1.75, 2.0, "csatorna-hibamodell\n(vesztés, késleltetés,\nkiesés) → watchdog →\nbeavatkozók → 60 s\nfizikai lépés", fontsize=7,
            color=INK2, va="center")
    ax.text(6.0, 0.35, "a következő periódus csak akkor indul, ha a parancsok megérkeztek (lépésszinkron)", ha="center",
            fontsize=7.3, style="italic", color=INK2, bbox=dict(fc="white", ec="none", pad=1))
    ment(fig, "02_hurok_szekvencia.png")


def abra_forgatokonyv():
    fk = kornyezet.letrehoz(MAG * 1000)
    s = slice(kornyezet.KIERTEKELES_KEZDETE, fk.lepesek)
    t = np.arange(fk.lepesek)[s] / P.LEPES_NAPONTA
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(SZ, 3.6), sharex=True, gridspec_kw={"height_ratios": [1.1, 1]})
    a1.plot(t, fk.t_kulso[s], color=KEK, lw=1.2, label="külső hőmérséklet [°C]")
    a1.set_ylabel("külső hőm. [°C]")
    for z, (ls, nev) in enumerate(zip(["-", "--", ":", "-"], ["Z1 iroda", "Z2 iroda", "Z3 iroda", "Z4 tárgyaló"])):
        a2.step(t, fk.szemelyek[s][:, z], where="post", lw=1.0 if z < 3 else 1.3,
                color=[KEK, ZOLD, LILA, NARANCS][z], ls=ls, label=nev)
    a2.set_ylabel("jelenlévők [fő]")
    a2.set_xlabel("idő [nap] (1 = hétfő 00:00)")
    a2.legend(fontsize=7, ncol=4, loc="upper right")
    a1.set_title("(a) külső hőmérséklet a vizsgált héten", fontsize=9)
    a2.set_title("(b) jelenlét zónánként", fontsize=9)
    vesszo(a1, a2)
    fig.tight_layout()
    ment(fig, "03_forgatokonyv.png")
    return fk


def abra_het(fk):
    nA, rA, _ = futtat(fk, "A")
    nB, rB, _ = futtat(fk, "B")
    s = slice(3 * P.LEPES_NAPONTA, 5 * P.LEPES_NAPONTA)
    t = np.arange(fk.lepesek)[s] / P.LEPES_NAPONTA
    fig, ax = plt.subplots(3, 2, figsize=(SZ, 5.4), sharex=True, gridspec_kw={"height_ratios": [1.3, 0.7, 1.1]})
    for j, (z, cim) in enumerate(((0, "Z1 iroda"), (3, "Z4 tárgyaló"))):
        jelen = fk.szemelyek[s][:, z] > 0
        for r, st in ((rA, "A"), (rB, "B")):
            ax[0, j].plot(t, r["t_levego"][s][:, z], color=STR[st]["color"], ls=STR[st]["ls"], lw=1.1, label=STR[st]["nev"])
            ax[1, j].step(t, r["szelep"][s][:, z], where="post", color=STR[st]["color"], ls=STR[st]["ls"], lw=0.8)
            ax[2, j].plot(t, r["co2"][s][:, z], color=STR[st]["color"], ls=STR[st]["ls"], lw=1.1)
        ax[0, j].axhspan(P.T_KOMFORT_MIN, P.T_KOMFORT_MAX, color=ZOLD, alpha=0.08, lw=0)
        ax[0, j].fill_between(t, 14, 14.6, where=jelen, color=INK2, alpha=0.6, lw=0, step="post")
        ax[2, j].axhline(P.CO2_KOMFORT_MAX, color=INK, lw=0.8, ls=":")
        ax[0, j].set_ylim(14, 25)
        ax[0, j].set_title(cim, fontsize=9)
        ax[2, j].set_xlabel("idő [nap] (3 = szerda 00:00)")
        vesszo(ax[0, j], ax[1, j], ax[2, j])
    ax[0, 0].set_ylabel("levegő [°C]")
    ax[1, 0].set_ylabel("szelep [%]")
    ax[2, 0].set_ylabel("CO2 [ppm]")
    ax[0, 0].text(3.02, 14.9, "jelenlét", fontsize=6.5, color=INK2)
    ax[2, 1].text(3.02, P.CO2_KOMFORT_MAX + 30, "1220 ppm határ", fontsize=6.5)
    ax[0, 0].legend(fontsize=7, loc="upper left")
    fig.tight_layout()
    ment(fig, "04_het_A_B.png")


def racs(mag):
    return pd.DataFrame(json.loads((ER / f"mc_racs_{mag}.json").read_text(encoding="utf-8")))


def abra_atvaltas():
    d = racs(MAG)
    d2 = racs(MAG + 1)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(SZ, 3.0))
    for st in ("A", "B"):
        x = d[d.strategia == st]
        x2 = d2[d2.strategia == st]
        if st == "A":
            x = x[x.p_hiszterezis == 0.6]
            x2 = x2[x2.p_hiszterezis == 0.6]
        else:
            elso = x[x.p_keszenlet == 19.0]
            a1.plot(elso.homerseklet_szemelyora + elso.co2_szemelyora, elso.futes_kwh, "x", ms=6, color=INK2, ls="",
                    label="B, 1. iteráció (19 °C készenlét)")
            a2.plot(elso.homerseklet_szemelyora, elso.co2_szemelyora, "x", ms=6, color=INK2, ls="")
            x = x[x.p_keszenlet == 20.0]
            x2 = x2[x2.p_keszenlet == 20.0]
        tot = x.homerseklet_szemelyora + x.co2_szemelyora
        a1.plot(tot, x.futes_kwh, STR[st]["marker"], ms=5, mfc="white", mec=STR[st]["color"], mew=1.2, ls="", label=STR[st]["nev"])
        a1.plot(x2.homerseklet_szemelyora + x2.co2_szemelyora, x2.futes_kwh, STR[st]["marker"], ms=3, color=STR[st]["color"],
                alpha=0.4, ls="")
        a2.plot(x.homerseklet_szemelyora, x.co2_szemelyora, STR[st]["marker"], ms=5, mfc="white", mec=STR[st]["color"], mew=1.2, ls="")
    for st, kulcs in (("A", dict(p_alapjel=21.5, p_fokozat=2.0, p_hiszterezis=0.6)), ("B", dict(p_alapjel=21.5, p_co2_kuszob=800.0, p_keszenlet=20.0))):
        r = d[(d.strategia == st)]
        for k, v in kulcs.items():
            r = r[r[k] == v]
        r = r.iloc[0]
        a1.plot(r.homerseklet_szemelyora + r.co2_szemelyora, r.futes_kwh, STR[st]["marker"], ms=10, color=STR[st]["color"], mec="white")
        a2.plot(r.homerseklet_szemelyora, r.co2_szemelyora, STR[st]["marker"], ms=10, color=STR[st]["color"], mec="white")
    a1.set_xlabel("diszkomfort [személyóra / zóna / hét]\n(hőmérséklet + CO2)")
    a1.set_ylabel("fűtési hő [kWh / zóna / hét]")
    a2.set_xlabel("hőmérsékleti diszkomfort [személyóra]")
    a2.set_ylabel("CO2-diszkomfort [személyóra]")
    a1.set_title("(a) energia–komfort átváltás", fontsize=9)
    a2.set_title("(b) a diszkomfort összetétele", fontsize=9)
    a1.legend(fontsize=7, loc="upper right")
    a2.annotate("A, 1. ventilátorfokozat", (2.0, 6.22), xytext=(2.6, 5.0), fontsize=7, arrowprops=dict(arrowstyle="->", lw=0.6))
    vesszo(a1, a2)
    fig.tight_layout()
    ment(fig, "05_atvaltas.png")


def abra_kapcsolas():
    d = racs(MAG)
    a = d[(d.strategia == "A") & (d.p_alapjel == 21.5) & (d.p_fokozat == 2)].sort_values("p_hiszterezis")
    b = d[(d.strategia == "B") & (d.p_alapjel == 21.5) & (d.p_co2_kuszob == 800) & (d.p_keszenlet == 20.0)].iloc[0]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(SZ, 2.7))
    a1.plot(a.p_hiszterezis, a.szelep_kapcsolas, "s-", color=KEK, mfc="white", label="A: be-ki szelep")
    a1.axhline(b.szelep_kapcsolas, color=NARANCS, ls="--", label="B: PI, minimális nyitással")
    a1.set_xlabel("az A termosztát hiszterézise [K]")
    a1.set_ylabel("szelepnyitás/-zárás [db / zóna / hét]")
    a1.legend(fontsize=7)
    ax2 = a2
    ertek = [a[a.p_hiszterezis == 0.6].iloc[0].fokozat_kapcsolas, b.fokozat_kapcsolas]
    rud = ax2.bar(["A (időprogram)", "B (CO2-vezérelt)"], ertek, color=[KEK, NARANCS], hatch=["//", ".."], edgecolor="white", width=0.55)
    for r, v in zip(rud, ertek):
        ax2.text(r.get_x() + r.get_width() / 2, v + 1, f"{v:.1f}".replace(".", ","), ha="center", fontsize=8)
    ax2.set_ylabel("ventilátorfokozat-váltás [db / zóna / hét]")
    ax2.grid(axis="x", visible=False)
    a1.set_title("(a) szelep", fontsize=9)
    a2.set_title("(b) ventilátor", fontsize=9)
    vesszo(a1)
    fig.tight_layout()
    ment(fig, "06_kapcsolasok.png")


def abra_halozat():
    h = pd.DataFrame(json.loads((ER / f"mc_halozat_{MAG}.json").read_text(encoding="utf-8")))
    fig, ax = plt.subplots(1, 3, figsize=(SZ, 2.6))
    for st in ("A", "B"):
        k = h[(h.strategia == st) & (h.hiba == "kesleltetes")].sort_values("ertek")
        ax[0].plot(k.ertek, k.homerseklet_szemelyora, STR[st]["marker"] + STR[st]["ls"], color=STR[st]["color"], mfc="white", ms=4,
                   label=st)
        v = h[(h.strategia == st) & (h.hiba == "parancs_vesztes")].sort_values("ertek")
        alap = k[k.ertek == 0].iloc[0]
        ax[1].plot([0] + list(v.ertek * 100), [alap.homerseklet_szemelyora] + list(v.homerseklet_szemelyora),
                   STR[st]["marker"] + STR[st]["ls"], color=STR[st]["color"], mfc="white", ms=4)
    ax[0].set_xlabel("parancskésleltetés [perc]")
    ax[0].set_ylabel("hőm. diszkomfort [személyóra]")
    ax[1].set_xlabel("parancsvesztés [%]")
    ax[0].legend(fontsize=7, title="stratégia", title_fontsize=7)
    b = h[(h.strategia == "B") & h.hiba.str.startswith("kieses")]
    perc = sorted(b.ertek.unique())
    xw = np.arange(len(perc))
    for i, (tip, szin, minta, nev) in enumerate((("kieses_watchdoggal", ZOLD, "..", "helyi tartaléktermosztát"),
                                                 ("kieses_fix_tartalek", KEK, "xx", "fix 30% tartalék"),
                                                 ("kieses_watchdog_nelkul", INK2, "//", "watchdog nélkül"))):
        sorok = [b[(b.hiba == tip) & (b.ertek == p)].iloc[0] for p in perc]
        y = [r.homerseklet_perc + r.co2_perc for r in sorok]
        rud = ax[2].bar(xw + (i - 1) * 0.27, y, 0.25, color=szin, hatch=minta, edgecolor="white", label=nev)
        for r, v in zip(rud, y):
            ax[2].text(r.get_x() + r.get_width() / 2, v + 6, f"{v:.0f}", ha="center", fontsize=6.3, rotation=90, va="bottom")
    ax[2].set_xticks(xw, [f"{int(p)} perc" if p < 60 else f"{int(p / 60)} óra" for p in perc])
    ax[2].set_ylabel("komforton kívül, B (hőm. + CO2) [perc]")
    ax[2].set_xlabel("kiesés hossza (szerda 05:00-tól)")
    ax[2].legend(fontsize=6.5, loc="upper left")
    ax[2].set_ylim(0, 560)
    ax[2].grid(axis="x", visible=False)
    for a_, t in zip(ax, ("(a) késleltetés", "(b) vesztés", "(c) teljes kiesés")):
        a_.set_title(t, fontsize=9)
    vesszo(ax[0], ax[1])
    fig.tight_layout()
    ment(fig, "07_halozati_erzekenyseg.png")


def abra_korut():
    o = json.loads((ER / "mqtt" / "kiserletek_osszegzes.json").read_text(encoding="utf-8"))
    fig, ax = plt.subplots(figsize=(SZ, 2.4))
    nevek = [("K1_A", "A, QoS 1"), ("K2_B", "B, QoS 1"), ("K4_B_qos0", "B, QoS 0"), ("K3_B_hibak", "B, QoS 1, hibainjektálással")]
    for i, (k, nev) in enumerate(nevek):
        if k not in o:
            continue
        p = o[k]["korut_ms"]
        ax.plot([p["p50"], p["p95"], p["p99"], p["max"]], [i] * 4, color=INK2, lw=0.8)
        for x, jel in zip((p["p50"], p["p95"], p["p99"], p["max"]), ("o", "s", "^", "x")):
            ax.plot(x, i, jel, color=[KEK, NARANCS, ZOLD, LILA][i], mfc="white", ms=7)
    ax.set_yticks(range(len(nevek)), [n for _, n in nevek])
    ax.set_xscale("log")
    ax.set_xlabel("körülfordulási idő: mérés publikálása → utolsó parancs fogadása [ms]")
    ax.legend(handles=[plt.Line2D([], [], ls="", marker=m, color=INK2, mfc="white", label=l)
                       for m, l in (("o", "medián"), ("s", "p95"), ("^", "p99"), ("x", "maximum"))], fontsize=7, ncol=4,
              loc="upper center", bbox_to_anchor=(0.5, 1.2))
    ax.grid(axis="y", visible=False)
    ment(fig, "08_korulfordulasi_ido.png")


def abra_hibainjektalas():
    m = ER / "mqtt" / "K3_B_hibak"
    r = np.load(m / "szimulator_lefutas.npz")
    e = pd.read_csv(m / "esemenyek.csv")
    fk = kornyezet.letrehoz(MAG)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(SZ, 2.9))
    s = slice(int(3.10 * 1440), int(3.45 * 1440))
    t = np.arange(fk.lepesek)[s] / 1440
    a1.axvspan(3.208, 3.292, color=NARANCS, alpha=0.15, lw=0)
    a1.step(t, r["parancs_szelep"][s][:, 0], where="post", color=INK2, lw=0.8, ls=":", label="kiadott parancs")
    a1.step(t, r["szelep"][s][:, 0], where="post", color=KEK, lw=1.2, label="érvényes beavatkozás")
    a1.set_ylabel("Z1 szelep [%]")
    a1.set_xlabel("idő [nap] (szerda 02:24 – 10:48)")
    wd = e[(e.esemeny == "WATCHDOG_TARTALEK") & (e.zona == "Z1")]
    for _, x in wd.iterrows():
        a1.annotate("watchdog: helyi\ntartaléktermosztát", (x.nap + 0.002, 100), xytext=(x.nap + 0.10, 70), fontsize=7,
                    arrowprops=dict(arrowstyle="->", lw=0.6))
    a1.legend(fontsize=7, loc="upper left")
    a1.set_title("(a) 2 órás kiesés szerda hajnalban", fontsize=9)
    s2 = slice(int(2.2 * 1440), int(2.7 * 1440))
    t2 = np.arange(fk.lepesek)[s2] / 1440
    a2.axvspan(2.3, 2.6, color=NARANCS, alpha=0.15, lw=0)
    a2.plot(t2, r["co2"][s2][:, 1], color=NARANCS, lw=1.1, label="valódi CO2 (Z2)")
    a2.axhline(P.CO2_KOMFORT_MAX, color=INK, lw=0.8, ls=":")
    a2.step(t2, 400 + 100 * r["fokozat"][s2][:, 1], where="post", color=LILA, lw=0.9, label="ventilátorfokozat (400 + 100·fokozat)")
    a2.set_ylabel("CO2 [ppm]")
    a2.set_xlabel("idő [nap] (hétfő)")
    a2.legend(fontsize=6.5, loc="upper left")
    a2.set_title("(b) CO2-érzékelőhiba Z2-ben", fontsize=9)
    vesszo(a1, a2)
    fig.tight_layout()
    ment(fig, "09_hibainjektalas.png")


def abra_gazdasag():
    g = json.loads((ER / f"gazdasag_{MAG}.json").read_text(encoding="utf-8"))
    a = g["alapeset"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(SZ, 2.6), gridspec_kw={"width_ratios": [1, 1.4]})
    rud = a1.bar(["A", "B"], [a["alap_ft_ev"] / 1000, a["uj_ft_ev"] / 1000], color=[KEK, NARANCS], hatch=["//", ".."],
                 edgecolor="white", width=0.5)
    for r, v in zip(rud, (a["alap_ft_ev"], a["uj_ft_ev"])):
        a1.text(r.get_x() + r.get_width() / 2, v / 1000 + 1, f"{v / 1000:.0f}", ha="center", fontsize=8)
    a1.set_ylabel("energiaköltség [ezer Ft / zóna / idény]")
    a1.grid(axis="x", visible=False)
    sorok = [(f"{s['parameter']} = {s['ertek']:g}", s["megterules_ev"]) for s in g["erzekenyseg"]]
    cimke = {"hoar_ft_kwh": "hőár", "villamos_ft_kwh": "villamosenergia-ár", "egyenerteku_het": "idényhossz",
             "beruhazas_ft_zona": "beruházás"}
    y = np.arange(len(g["erzekenyseg"]))
    a2.barh(y, [s["megterules_ev"] for s in g["erzekenyseg"]], color=INK2, height=0.6)
    a2.axvline(a["megterules_ev"], color=NARANCS, ls="--", lw=1.0, label=f"alapeset: {a['megterules_ev']:.1f} év".replace(".", ","))
    a2.set_yticks(y, [f"{cimke[s['parameter']]}: {s['ertek']:,.0f}".replace(",", " ") for s in g["erzekenyseg"]], fontsize=7)
    a2.set_xlabel("megtérülési idő [év]")
    a2.legend(fontsize=7, loc="lower right")
    a2.grid(axis="y", visible=False)
    a1.set_title("(a) éves energiaköltség", fontsize=9)
    a2.set_title("(b) megtérülés érzékenysége", fontsize=9)
    vesszo(a2, y=False)
    fig.tight_layout()
    ment(fig, "11_gazdasag.png")


def main():
    abra_cps()
    abra_hurok()
    fk = abra_forgatokonyv()
    abra_het(fk)
    if (ER / f"mc_racs_{MAG}.json").exists():
        abra_atvaltas()
        abra_kapcsolas()
    if (ER / f"mc_halozat_{MAG}.json").exists():
        abra_halozat()
    if (ER / f"gazdasag_{MAG}.json").exists():
        abra_gazdasag()
    if (ER / "mqtt" / "kiserletek_osszegzes.json").exists():
        abra_korut()
        abra_hibainjektalas()
        mf = ER / "mqtt" / "K2_B" / "muszerfal.png"
        if mf.exists():
            shutil.copy(mf, KI / "10_muszerfal.png")
            print("  -> 10_muszerfal.png")


if __name__ == "__main__":
    main()
