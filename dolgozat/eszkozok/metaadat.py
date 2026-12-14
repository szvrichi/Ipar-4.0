"""A Word-mentés után a dokumentum metaadataiba (szerző, utolsó módosító) a dolgozat szerzőjét írja.

A Word mentéskor a bejelentkezett felhasználó nevét teszi az „utoljára módosította” mezőbe;
ez a lépés a word_frissit.ps1 után futtatandó.

Futtatás:  python eszkozok/metaadat.py
"""
import re
import shutil
import zipfile
from pathlib import Path

SZERZO = "Szabó-Varga Richárd"
GY = Path(__file__).resolve().parents[1]

for docx in GY.glob("RUVLPY_Szabo-Varga_Richard_*.docx"):
    tmp = docx.with_suffix(".tmp")
    with zipfile.ZipFile(docx) as be, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as ki:
        for elem in be.infolist():
            adat = be.read(elem.filename)
            if elem.filename == "docProps/core.xml":
                s = adat.decode("utf-8")
                s = re.sub(r"<dc:creator>.*?</dc:creator>", f"<dc:creator>{SZERZO}</dc:creator>", s)
                s = re.sub(r"<cp:lastModifiedBy>.*?</cp:lastModifiedBy>", f"<cp:lastModifiedBy>{SZERZO}</cp:lastModifiedBy>", s)
                adat = s.encode("utf-8")
            ki.writestr(elem, adat)
    shutil.move(tmp, docx)
    print("metaadat javítva:", docx.name)
