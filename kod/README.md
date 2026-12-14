# Irodai zónák fűtés- és szellőzésszabályozása MQTT-n

Szabó-Varga Richárd (RUVLPY) · Ipar 4.0 technológiák, házi feladat (megajánlott jegy) · Széchenyi István Egyetem

Négy irodai zóna (három iroda és egy tárgyaló) szimulált fűtés- és szellőzésszabályozása. A szabályozási hurok MQTT-n keresztül záródik: a szimulátor publikálja a méréseket, a szabályozó döntést hoz, és parancsot publikál, amelyet a szimulátor beavatkozói végrehajtanak.

Két stratégiát hasonlítok össze ugyanazokon a véletlen heteken:
- **A:** időprogramos termosztát;
- **B:** igényvezérelt szabályozás jelenlét és CO2 alapján.

Összevetett mutatók:
- energia;
- a komfortsávon kívül töltött idő;
- a beavatkozók kapcsolásainak száma.

## Telepítés

- **Python 3.11 vagy újabb.** A fejlesztés Python 3.14-gyel készült.
- **Eclipse Mosquitto 2.x.** Windows alatt: `winget install EclipseFoundation.Mosquitto`.

```
python -m venv .venv
.venv\Scripts\activate          # Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Szerkezet

| Útvonal | Tartalom |
|---|---|
| `klima/parameterek.py` | állandók: időlépés, komforthatárok (EN 16798-1 II.), légkezelő, érzékelők, MQTT-témák |
| `klima/kornyezet.py` | forgatókönyv: zónaparaméterek, decemberi időjárás, jelenlét; több hét összefűzése |
| `klima/epulet.py` | kétcsomópontos RC termikus modell, CO2-mérleg, szelepmozgató-dinamika, érzékelők |
| `klima/szabalyozok.py` | A: időprogramos termosztát; B: jelenlét, optimális indítás, PI-szelep, CO2-szellőzés |
| `klima/halozat.py` | csatorna-hibamodell (vesztés, késleltetés, kiesés) és a beavatkozó watchdogja |
| `klima/uzenet.py` | a mérés és a parancs JSON-sémája, ellenőrzés |
| `klima/mutatok.py` | energia, komfortperc, személyóra, kapcsolásszám, bootstrap-intervallum |
| `klima/futtato.py` | a zárt hurok hálózat nélküli futtatása (az MQTT-futás bitre pontos referenciája) |
| `szimulator.py` | a fizikai oldal MQTT-csomópontja (érzékelők, beavatkozók, lépésszinkron) |
| `szabalyozo.py` | a szabályozó MQTT-csomópontja |
| `muszerfal.py` | élő műszerfal vagy pillanatkép |
| `monte_carlo.py` | a két stratégia paraméterrácsa 40 hét × 4 zónán; hálózati érzékenység (`--halozat`) |
| `gazdasag.py` | energiaköltség, megtérülés, érzékenységvizsgálat |
| `kiserletek.py` | MQTT-kísérletek (K1–K4) saját brókerrel az 1885-ös porton |
| `abrak.py` | a dolgozat ábrái (`../dolgozat/abrak/`) |
| `tests/` | 30 pytest-teszt; a `test_hurok_mqtt.py` a 1883-as porton futó brókert igényli |
| `eredmenyek/` | a dolgozatban közölt összes eredmény |

## Az eredmények előállítása

```
python -m pytest                                  # 30 teszt
python monte_carlo.py --mag 2026 --hetek 40       # ~4 perc
python monte_carlo.py --mag 2027 --hetek 40
python monte_carlo.py --mag 2026 --hetek 20 --halozat
python gazdasag.py
python kiserletek.py                              # ~3 perc, saját Mosquitto-példány
python abrak.py
```

## Élő bemutató

```
mosquitto -c mosquitto/mosquitto.conf -v
python szabalyozo.py --port 1885 --strategia B
python muszerfal.py --port 1885
python szimulator.py --port 1885
```

Hibainjektálás a szimulátorban:
- `--meres-vesztes 0.05`;
- `--parancs-vesztes 0.2`;
- `--kesleltetes 5` (perc);
- `--kieses 3.208:3.292` (nap);
- `--erzekelo-hiba Z2:co2:2.3:2.6`.

## MQTT-témák

| Téma | Irány | Tartalom |
|---|---|---|
| `sze/ipar40/epulet_b/emelet2/zona/{Z1..Z4}/meres` | szimulátor → szabályozó | `homerseklet`, `co2` mennyiségenként `{ertek, egyseg, u, allapot}`; `jelenlet`, `seq`, `t_pub_ns` |
| `sze/ipar40/epulet_b/emelet2/szimulator/utem` | szimulátor → szabályozó | `{seq, zonak}` – az adott periódusban elküldött mérések |
| `sze/ipar40/epulet_b/emelet2/zona/{Z1..Z4}/parancs` | szabályozó → szimulátor | `szelep_szazalek`, `ventilator_fokozat`, `strategia`, `alapjel_c`, `seq` |
| `.../szimulator/allapot`, `.../szabalyozo/allapot` | – | `FUT` / `VEGE` / `OFFLINE` (Last Will, retained) |

## Biztonság

A bróker csak a `127.0.0.1` címen érhető el. Épületfelügyeleti üzemben a következők kellenek:
- TLS-titkosítás;
- hitelesítés;
- témaszintű ACL: a szabályozó csak parancsot, az érzékelő csak mérést írhat;
- a beavatkozó saját watchdogja, ahogy itt is.
