# IPAR 4.0 Házi Feladat – Szabó-Varga Richárd

**Irodai zónák fűtés- és szellőzésszabályozása MQTT-n: igényvezérelt stratégia és az energia–komfort átváltás mérése szimulált téli héten**

Szabó-Varga Richárd · RUVLPY · Mérnökinformatikus (BSc), nappali tagozat · Széchenyi István Egyetem, Ipar 4.0 technológiák, 2026/27-1

| Útvonal | Leírás |
|---|---|
| `dolgozat/RUVLPY_Szabo-Varga_Richard_esszé.docx` | a dolgozat |
| `dolgozat/abrak/` | a dolgozat ábrái |
| `dolgozat/szoveg.txt`, `dolgozat/eszkozok/` | a dolgozat forrásszövege és építőszkriptjei |
| `kod/` | forráskód, tesztek, eredmények – lásd `kod/README.md` |
| `TemavalasztoAdatlap_SzaboVargaRichard_RUVLPY.docx` | témaválasztó adatlap |
| `TERV.md` | munkaterv és kikötések |
| `forrás/` | a tanszéki bemeneti anyagok (követelmények, sablonok, témaajánlatok) – nem publikálandó, a `.gitignore` kizárja |

## A dolgozat újraépítése

```
cd dolgozat
..\kod\.venv\Scripts\python eszkozok\epit.py          # .docx a szoveg.txt-ből és az ábrákból (a forrás/ sablonjával)
powershell -File eszkozok\word_frissit.ps1            # jegyzékek és mezők frissítése Wordben
..\kod\.venv\Scripts\python eszkozok\metaadat.py      # szerző és utolsó módosító a metaadatokban
```
