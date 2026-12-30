"""Export Bible passages from the Szentírás.eu REST API."""

from __future__ import annotations

import html
import json
import os
import re
import time
from collections import deque
from pathlib import Path
from typing import Any

import requests

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_REFERENCES_FILE = BASE_DIR / "references.json"
DEFAULT_OUTPUT_FILE = BASE_DIR / "verse_export.txt"
API_URL = "https://szentiras.eu/api/idezet"
REQUEST_TIMEOUT = 10
MAX_RETRIES = 3
DEFAULT_RETRY_BACKOFF = 2.0
DEFAULT_RATE_LIMIT = 60
DEFAULT_RATE_WINDOW = 60.0


class RequestRateLimiter:
    """Keep requests under the API's rolling per-minute limit without needless sleeps."""

    def __init__(self, limit: int = DEFAULT_RATE_LIMIT, window: float = DEFAULT_RATE_WINDOW, clock=time.monotonic, sleeper=time.sleep):
        self.limit = limit
        self.window = window
        self.clock = clock
        self.sleeper = sleeper
        self.request_times: deque[float] = deque()

    def wait(self) -> None:
        while True:
            now = self.clock()
            while self.request_times and now - self.request_times[0] >= self.window:
                self.request_times.popleft()
            if len(self.request_times) < self.limit:
                self.request_times.append(now)
                return
            self.sleeper(max(0.0, self.window - (now - self.request_times[0])))


_rate_limiter = RequestRateLimiter()


def references_path() -> Path:
    return Path(os.getenv("REFERENCES_FILE_PATH", str(DEFAULT_REFERENCES_FILE))).expanduser()


def output_path() -> Path:
    return Path(os.getenv("OUTPUT_FILE_PATH", str(DEFAULT_OUTPUT_FILE))).expanduser()


def load_verse_references(path: str | os.PathLike[str] | None = None) -> list[str]:
    """Load passage references from JSON, returning an empty list on input errors."""
    file_path = Path(path).expanduser() if path is not None else references_path()
    try:
        with file_path.open("r", encoding="utf-8") as file:
            references = json.load(file)
    except FileNotFoundError:
        print(f"HIBA: A {file_path} fájl nem található.")
        return []
    except json.JSONDecodeError as error:
        print(f"HIBA: JSON dekódolási hiba a {file_path} fájlban: {error}")
        return []
    except OSError as error:
        print(f"HIBA: A {file_path} fájl nem olvasható: {error}")
        return []

    if not isinstance(references, list) or not all(isinstance(item, str) for item in references):
        print(f"HIBA: A {file_path} fájl tartalma nem szövegek listája.")
        return []
    if not references:
        print(f"FIGYELMEZTETÉS: A {file_path} fájl nem tartalmaz hivatkozásokat.")
    return references


def clean_html(text: str) -> str:
    """Remove markup without dropping text, preserving meaningful line breaks."""
    text = html.unescape(str(text)).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]*>", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return text.strip()


def _payload(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Az API válasza nem JSON-objektum.")
    payload = data.get("valasz", data)
    if not isinstance(payload, dict):
        raise ValueError("Az API válaszának törzse nem objektum.")
    return payload


def _verse_text(verse: Any) -> str:
    if not isinstance(verse, dict):
        raise ValueError("Az API egyik verse nem objektum.")
    value = verse.get("szoveg", verse.get("text"))
    if not isinstance(value, str):
        raise ValueError("Az API egyik verse nem tartalmaz szöveget.")
    return clean_html(value)


def _verse_reference(verse: Any, fallback: str) -> str:
    if not isinstance(verse, dict):
        return fallback
    location = verse.get("hely")
    if isinstance(location, dict) and isinstance(location.get("szep"), str):
        return location["szep"]
    if isinstance(verse.get("reference"), str):
        return verse["reference"]
    return fallback


def _translation_name(payload: dict[str, Any], fallback: str) -> str:
    value = payload.get("forditas", payload.get("translation", {}))
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("nev", "name", "shortName", "code"):
            if isinstance(value.get(key), str) and value[key].strip():
                return value[key]
    return fallback


def get_verse(reference: str, translation: str = "SZIT") -> dict[str, str] | None:
    """Fetch one passage. Returns None after reporting a recoverable error."""
    api_key = os.getenv("SZENTIRAS_API_KEY")
    if not api_key:
        print("HIBA: A SZENTIRAS_API_KEY nincs beállítva.")
        return None

    base_url = os.getenv("SZENTIRAS_API_URL", API_URL).rstrip("/")
    url = f"{base_url}/{requests.utils.quote(reference, safe='')}/{requests.utils.quote(translation, safe='')}"
    print(f"Lekérés: {url}")
    for attempt in range(MAX_RETRIES + 1):
        try:
            _rate_limiter.wait()
            response = requests.get(url, headers={"X-API-Key": api_key}, timeout=REQUEST_TIMEOUT)
            if response.status_code == 429 and attempt < MAX_RETRIES:
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = max(0.0, float(retry_after)) if retry_after else DEFAULT_RETRY_BACKOFF**attempt
                except (TypeError, ValueError):
                    delay = DEFAULT_RETRY_BACKOFF**attempt
                print(f"FIGYELMEZTETÉS: Sebességkorlát, újrapróbálkozás {delay:.1f} mp múlva.")
                time.sleep(delay)
                continue
            response.raise_for_status()
            data = response.json()
            payload = _payload(data)
            verses = payload.get("versek", payload.get("verses"))
            if not isinstance(verses, list) or not verses:
                raise ValueError("Az API nem adott vissza verseket.")
            text = "\n".join(_verse_text(verse) for verse in verses)
            return {
                "text": text,
                "reference": _verse_reference(verses[0], reference),
                "translation": _translation_name(payload, translation),
            }
        except requests.RequestException as error:
            if isinstance(error, requests.HTTPError) and getattr(error.response, "status_code", None) == 429 and attempt < MAX_RETRIES:
                time.sleep(DEFAULT_RETRY_BACKOFF**attempt)
                continue
            print(f"HIBA: Nem sikerült lekérni a verset ({reference}): {error}")
            break
        except (ValueError, TypeError, KeyError) as error:
            print(f"HIBA: Hibás API-válasz ({reference}): {error}")
            break
    return None


def export_all_verses(
    references_file: str | os.PathLike[str] | None = None,
    output_file: str | os.PathLike[str] | None = None,
    translation: str = "SZIT",
) -> Path | None:
    """Export all references and return the output path, or None without input."""
    references = load_verse_references(references_file)
    if not references:
        print("Nincsenek hivatkozások a references.json fájlban.")
        return None

    destination = Path(output_file).expanduser() if output_file is not None else output_path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="\n") as file:
        for reference in references:
            verse = get_verse(reference, translation)
            if verse:
                file.write(f"{verse['text']}\n{verse['reference']} - {verse['translation']}\n\n")
            else:
                file.write(f"HIBA: Nem sikerült lekérni a következő hivatkozást: {reference}\n\n")

    print(f"Az összes idézet exportálása befejeződött: {destination}")
    return destination


if __name__ == "__main__":
    export_all_verses()
