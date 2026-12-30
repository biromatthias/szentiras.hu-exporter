import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

import szentiras_export as exporter


def response(payload, status=200):
    result = Mock(status_code=status, text=json.dumps(payload, ensure_ascii=False))
    result.json.return_value = payload
    result.raise_for_status.return_value = None
    return result


class ExporterTests(unittest.TestCase):
    def setUp(self):
        self.key = patch.dict(os.environ, {"SZENTIRAS_API_KEY": "test-key"}, clear=False)
        self.key.start()
        self.addCleanup(self.key.stop)

    def test_full_multi_verse_response_is_not_truncated(self):
        payload = {"valasz": {"versek": [
            {"szoveg": "<em>Cím</em><br>Első sor"},
            {"szoveg": "Második sor és a teljes vég"},
        ], "forditas": {"nev": "SZIT"}}}
        with patch("szentiras_export.requests.get", return_value=response(payload)):
            result = exporter.get_verse("Jn3,16-17")
        self.assertEqual(result["text"], "Cím\nElső sor\nMásodik sor és a teljes vég")
        self.assertEqual(result["translation"], "SZIT")

    def test_direct_payload_shape_is_supported(self):
        payload = {"verses": [{"text": "Közvetlen válasz"}], "translation": {"name": "RUF"}}
        with patch("szentiras_export.requests.get", return_value=response(payload)):
            result = exporter.get_verse("Jn3,16")
        self.assertEqual(result["text"], "Közvetlen válasz")
        self.assertEqual(result["translation"], "RUF")

    def test_html_entities_and_unicode_are_preserved(self):
        payload = {"valasz": {"versek": [{"szoveg": "Árvíztűrő <strong>tükörfúrógép</strong>&amp;<br/>vége"}]}}
        with patch("szentiras_export.requests.get", return_value=response(payload)):
            result = exporter.get_verse("Ézs1,1")
        self.assertEqual(result["text"], "Árvíztűrő tükörfúrógép&\nvége")

    def test_reference_and_translation_fallbacks(self):
        payload = {"valasz": {"versek": [{"szoveg": "szöveg", "reference": "Jn 3,16"}]}}
        with patch("szentiras_export.requests.get", return_value=response(payload)):
            result = exporter.get_verse("Jn3,16", "KG")
        self.assertEqual(result["reference"], "Jn 3,16")
        self.assertEqual(result["translation"], "KG")

    def test_missing_api_key(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(exporter.get_verse("Jn3,16"))

    def test_empty_verses_is_rejected(self):
        with patch("szentiras_export.requests.get", return_value=response({"valasz": {"versek": []}})):
            self.assertIsNone(exporter.get_verse("Jn3,16"))

    def test_malformed_json_is_rejected(self):
        bad = Mock(status_code=200, text="not json")
        bad.raise_for_status.return_value = None
        bad.json.side_effect = ValueError("bad json")
        with patch("szentiras_export.requests.get", return_value=bad):
            self.assertIsNone(exporter.get_verse("Jn3,16"))

    def test_missing_text_is_rejected_without_unbound_response(self):
        payload = {"valasz": {"versek": [{"hely": {"szep": "Jn 3,16"}}]}}
        with patch("szentiras_export.requests.get", return_value=response(payload)):
            self.assertIsNone(exporter.get_verse("Jn3,16"))

    def test_http_status_errors_are_handled(self):
        with patch("szentiras_export.time.sleep"):
            for status in (401, 403, 404, 429, 500, 503):
                mocked = Mock(status_code=status, headers={}, text="error")
                mocked.raise_for_status.side_effect = requests.HTTPError(str(status))
                with self.subTest(status=status), patch("szentiras_export.requests.get", return_value=mocked):
                    self.assertIsNone(exporter.get_verse("bad"))

    def test_rate_limit_retries_then_succeeds(self):
        limited = Mock(status_code=429, headers={"Retry-After": "0"}, text="rate limited")
        success = response({"valasz": {"versek": [{"szoveg": "Újra sikerült"}]}})
        with patch("szentiras_export.requests.get", side_effect=[limited, success]) as mocked, patch("szentiras_export.time.sleep") as sleeping:
            result = exporter.get_verse("Jn3,16")
        self.assertEqual(result["text"], "Újra sikerült")
        self.assertEqual(mocked.call_count, 2)
        sleeping.assert_called_once_with(0.0)

    def test_rate_limit_exhaustion_is_reported_as_failure(self):
        limited = Mock(status_code=429, headers={}, text="rate limited")
        with patch("szentiras_export.requests.get", return_value=limited) as mocked, patch("szentiras_export.time.sleep") as sleeping:
            result = exporter.get_verse("Jn3,16")
        self.assertIsNone(result)
        self.assertEqual(mocked.call_count, exporter.MAX_RETRIES + 1)
        self.assertEqual(sleeping.call_count, exporter.MAX_RETRIES)

    def test_rate_limiter_does_not_sleep_under_limit(self):
        sleeps = []
        limiter = exporter.RequestRateLimiter(limit=2, window=60, clock=lambda: 10, sleeper=sleeps.append)
        limiter.wait()
        limiter.wait()
        self.assertEqual(sleeps, [])

    def test_rate_limiter_waits_for_oldest_request(self):
        now = [0.0]
        sleeps = []

        def sleep(seconds):
            sleeps.append(seconds)
            now[0] += seconds

        limiter = exporter.RequestRateLimiter(limit=2, window=60, clock=lambda: now[0], sleeper=sleep)
        limiter.wait()
        now[0] = 1.0
        limiter.wait()
        now[0] = 2.0
        limiter.wait()
        self.assertEqual(sleeps, [58.0])

    def test_timeout_and_connection_errors_are_handled(self):
        for error in (requests.Timeout("timeout"), requests.ConnectionError("offline")):
            with self.subTest(error=type(error).__name__), patch("szentiras_export.requests.get", side_effect=error):
                self.assertIsNone(exporter.get_verse("Jn3,16"))

    def test_request_uses_key_and_timeout(self):
        payload = {"valasz": {"versek": [{"szoveg": "ok"}]}}
        with patch("szentiras_export.requests.get", return_value=response(payload)) as mocked:
            exporter.get_verse("Jn3,16")
        mocked.assert_called_once()
        kwargs = mocked.call_args.kwargs
        self.assertEqual(kwargs["headers"], {"X-API-Key": "test-key"})
        self.assertEqual(kwargs["timeout"], exporter.REQUEST_TIMEOUT)

    def test_load_invalid_json_returns_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text("{", encoding="utf-8")
            self.assertEqual(exporter.load_verse_references(path), [])

    def test_load_non_list_returns_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text(json.dumps({"reference": "Jn3,16"}), encoding="utf-8")
            self.assertEqual(exporter.load_verse_references(path), [])

    def test_custom_input_and_output_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "input.json"
            output_path = Path(directory) / "nested" / "output.txt"
            input_path.write_text(json.dumps(["Jn3,16"]), encoding="utf-8")
            with patch("szentiras_export.get_verse", return_value={"text": "Teljes idézet", "reference": "Jn 3,16", "translation": "SZIT"}):
                created = exporter.export_all_verses(input_path, output_path)
            self.assertEqual(created, output_path)
            self.assertEqual(output_path.read_text(encoding="utf-8"), "Teljes idézet\nJn 3,16 - SZIT\n\n")

    def test_export_continues_after_one_failed_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "input.json"
            output_path = Path(directory) / "output.txt"
            input_path.write_text(json.dumps(["bad", "good"]), encoding="utf-8")
            values = [None, {"text": "jó szöveg", "reference": "Jn 3,16", "translation": "SZIT"}]
            with patch("szentiras_export.get_verse", side_effect=values):
                exporter.export_all_verses(input_path, output_path)
            text = output_path.read_text(encoding="utf-8")
            self.assertIn("HIBA: Nem sikerült lekérni", text)
            self.assertIn("jó szöveg", text)

    def test_no_references_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "empty.json"
            output_path = Path(directory) / "output.txt"
            input_path.write_text("[]", encoding="utf-8")
            self.assertIsNone(exporter.export_all_verses(input_path, output_path))
            self.assertFalse(output_path.exists())


if __name__ == "__main__":
    unittest.main()
