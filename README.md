# Szentírás exporter

Python script that downloads the passages listed in `references.json` from the Szentírás.eu REST API and writes them to a text file.

## Features

- Processes multiple passage references in one run.
- Preserves every verse returned by the API, including long passages.
- Converts HTML line breaks to text line breaks and removes markup without dropping content.
- Continues exporting when one reference fails and records the error in the output.

## Requirements

- Python 3
- `requests`
- A Szentírás.eu API key

## Install

```bash
python3 -m pip install requests
```

## Configuration and usage

The default input file is `references.json` next to the script. The default output file is `verse_export.txt` in the same directory.

```bash
export SZENTIRAS_API_KEY="..."
python3 szentiras_export.py
```

Optional environment variables:

- `REFERENCES_FILE_PATH` – input JSON path
- `OUTPUT_FILE_PATH` – output text path
- `SZENTIRAS_API_URL` – API base URL override

The API key is sent in the `X-API-Key` header. Keep it out of source control.

## Input format

`references.json` is a JSON array of strings:

```json
[
  "Jn3,16",
  "1Kor13,4-7"
]
```

## Output

Each successful passage contains the complete returned text followed by its reference and translation. Failed references are written as explicit error lines so one failed request does not discard the rest of the export.

## Tests

Run the deterministic regression suite and syntax check:

```bash
python3 -m unittest -v
python3 -m py_compile szentiras_export.py test_szentiras_export.py
```

The regression suite covers multi-verse responses, HTML and Unicode, malformed responses, missing keys, HTTP errors, timeouts, custom paths, and export-file contents. Live API calls require a real `SZENTIRAS_API_KEY`.

The biblical text is provided by [Szentírás.eu](https://szentiras.eu).
