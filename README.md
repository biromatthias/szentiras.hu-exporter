Szentírás exporter

Python script, amely a references.json hivatkozásait lekéri a Szentírás.eu REST API-ból, majd verse_export.txt fájlba írja.

Követelmények: Python 3.10+, requests és Szentírás.eu API-kulcs.

Futtatás:
export SZENTIRAS_API_KEY="..."
python3 szentiras_export.py

A bemeneti útvonal a REFERENCES_FILE_PATH változóval módosítható. A kulcsot X-API-Key fejlécként küldi. Ellenőrzés: python3 -m py_compile szentiras_export.py.

A bibliai szöveget a Szentírás.eu szolgáltatja.