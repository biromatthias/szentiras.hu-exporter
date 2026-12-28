# Szentírás exporter

Python script, amely a `references.json` hivatkozásait lekéri a Szentírás.eu REST API-ból, és `verse_export.txt` fájlba menti.

## Funkciók

- Több hivatkozás feldolgozása egy futtatással.
- HTML-jelölések eltávolítása a kimenetből.
- API-hibák kezelése elemről elemre.

## Követelmények

Python és a `requests` csomag.

## Telepítés

```bash
pip install requests
```

## Konfiguráció és futtatás

```bash
export SZENTIRAS_API_KEY="..."
python3 szentiras_export.py
```

A bemeneti fájl alapértelmezés szerint a repóban lévő `references.json`. Másik útvonalhoz állítsd be a `REFERENCES_FILE_PATH` változót. A kulcsot a script `X-API-Key` fejlécként küldi.

## Fájlok

- `references.json` – feldolgozandó hivatkozások
- `szentiras_export.py` – exporter
- `verse_export.txt` – generált kimenet

## Ellenőrzés

```bash
python3 -m py_compile szentiras_export.py
```

A bibliai szöveget a Szentírás.eu szolgáltatja.