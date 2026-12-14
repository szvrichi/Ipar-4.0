"""Állandók és alapparaméterek – minden szám mellett a mértékegység."""

# --- Időlépés
DT_S = 60.0                     # szabályozási és mintavételi periódus [s]
ALLEPES = 6                     # a termikus modell belső lépései egy periódus alatt [-]
LEPES_NAPONTA = int(86400 / DT_S)  # 1440

# --- Komfort (EN 16798-1, II. kategória, irodák, fűtési idény)
T_KOMFORT_MIN = 20.0            # [°C]
T_KOMFORT_MAX = 24.0            # [°C]
CO2_KULSO = 420.0               # külső CO2-koncentráció [ppm]
CO2_TOBBLET_MAX = 800.0         # megengedett többlet a külső szint felett [ppm]
CO2_KOMFORT_MAX = CO2_KULSO + CO2_TOBBLET_MAX  # 1220 ppm

# --- Levegő
RHO_CP = 1.2 * 1005.0           # a levegő térfogati hőkapacitása [J/(m3·K)]

# --- Légkezelő
LEGHOZAM_FOKOZAT = (0.0, 100.0, 200.0, 350.0)   # ventilátorfokozatok légszállítása [m3/h]
HOVISSZANYERES = 0.70           # hővisszanyerő hatásfoka [-]
SFP_W_PER_M3S = 1500.0          # fajlagos ventilátorteljesítmény [W/(m3/s)]
INFILTRACIO_ACH = 0.15          # filtráció [1/h]

# --- Fűtés
RADIATOR_MAX_W = 2000.0         # radiátor névleges teljesítménye a zónában [W]
RADIATOR_KONVEKTIV = 0.7        # a radiátorhő konvektív (levegőbe jutó) hányada [-]

# --- Személyek
SZEMELY_HO_W = 75.0             # érzékelhető hőleadás irodai munkánál [W/fő]
SZEMELY_CO2_M3S = 5.0e-6        # CO2-kibocsátás irodai munkánál [m3/s/fő] (~18 l/h)

# --- Érzékelők
T_ERZ_FELBONTAS = 0.1           # hőmérő kvantálása [°C]
T_ERZ_ELTOLAS_SZORAS = 0.15     # hőmérő rendszeres eltolása érzékelőnként [°C]
T_ERZ_ZAJ = 0.05                # hőmérő mintánkénti zaja [°C]
T_ERZ_IDOALLANDO_S = 120.0      # hőmérő időállandója [s]
CO2_ERZ_ABS = 30.0              # NDIR CO2-érzékelő pontossága: ±(30 ppm + 3% a mért értékből)
CO2_ERZ_REL = 0.03
CO2_ERZ_IDOALLANDO_S = 60.0     # CO2-érzékelő időállandója [s]
CO2_ERZ_FELBONTAS = 1.0         # [ppm]

# --- MQTT
BROKER_HOST = "127.0.0.1"
BROKER_PORT = 1883
TEMA_ALAP = "sze/ipar40/epulet_b/emelet2"


def tema_meres(zona: str) -> str:
    return f"{TEMA_ALAP}/zona/{zona}/meres"


def tema_parancs(zona: str) -> str:
    return f"{TEMA_ALAP}/zona/{zona}/parancs"


TEMA_SZIMULATOR = f"{TEMA_ALAP}/szimulator/allapot"
TEMA_SZABALYOZO = f"{TEMA_ALAP}/szabalyozo/allapot"
