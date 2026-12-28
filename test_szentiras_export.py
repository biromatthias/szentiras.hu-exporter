import json, os, tempfile, unittest
from unittest.mock import patch, Mock
import szentiras_export as exporter

class ExporterTests(unittest.TestCase):
    def test_full_response_and_html_cleanup(self):
        response=Mock(status_code=200)
        response.json.return_value={'valasz':{'versek':[{'szoveg':'<em>Cím</em><br>Első'},{'szoveg':'Második'}],'forditas':{'nev':'SZIT'}}}
        response.raise_for_status.return_value=None
        with patch('szentiras_export.requests.get',return_value=response), patch.dict(os.environ,{'SZENTIRAS_API_KEY':'test'}):
            result=exporter.get_verse('Jn3,16')
        self.assertIn('Első',result['text']); self.assertIn('Második',result['text']); self.assertNotIn('<br>',result['text'])
    def test_missing_key(self):
        with patch.dict(os.environ,{},clear=True): self.assertIsNone(exporter.get_verse('Jn3,16'))
    def test_http_error(self):
        response=Mock(); response.raise_for_status.side_effect=exporter.requests.HTTPError('401')
        with patch('szentiras_export.requests.get',return_value=response), patch.dict(os.environ,{'SZENTIRAS_API_KEY':'test'}): self.assertIsNone(exporter.get_verse('bad'))

if __name__=='__main__': unittest.main()
