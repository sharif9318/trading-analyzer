import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import monitor as m


def start(test, handler):
    srv = m.ThreadingHTTPServer((m.HOST, 0), handler)
    worker = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
    worker.start()
    test.addCleanup(srv.server_close)
    test.addCleanup(worker.join, 2)
    test.addCleanup(srv.shutdown)
    return srv


CANDLE = dict(symbol="GOLD", timeframe="PERIOD_M15", candleCount=12,
              oldestOpenTime=1785735000, newestOpenTime=1785744900)


class MockAPI(m.BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.paths.append(self.path)
        if self.path == "/market-data/coverage":
            obj = {"coverage": [CANDLE, dict(CANDLE, symbol="GOLD#")]}
        elif self.server.good:
            obj = {"status": "ok", "database": "connected"}
        else:
            self.send_response(302)
            self.send_header("Location", "/not-allowed")
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(obj).encode())

    def log_message(self, *args):
        pass


class TestMonitor(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.gold = self.folder / "Gold5ForestEmaDemo_99887_decisions.csv"
        self.eur = self.folder / "EurUsdFadeRf2Demo_99887_decisions.csv"
        self.gold.write_text(m.HEADERS["GOLD"] + "\r\nG5-EMA-RF2-T,1796833800,0,0,long,1,2,3,4,0.39,0.4,SKIP\r\n", encoding="utf-8-sig")
        self.eur.write_text(m.HEADERS["EURUSD"] + "\n2026-12-10 09:00,2026-12-10 09:15,EURUSD,BUY,1,2,3,4,5,0.2,0.44,SKIP,BELOW_CUTOFF,1,2,3,0,83317799\n", encoding="utf-16")

    def test_mock_server_snapshot_and_origin(self):
        api = start(self, MockAPI)
        api.good, api.paths = True, []
        web = start(self, m.Handler)
        web.page = b"<h1>ok</h1>"

        def get(path, headers=None, status=200):
            client = http.client.HTTPConnection(m.HOST, web.server_port, timeout=2)
            try:
                client.request("GET", path, headers=headers or {})
                with client.getresponse() as res:
                    self.assertEqual(res.status, status)
                    self.assertIsNone(res.getheader("Access-Control-Allow-Origin"))
                    self.assertEqual(res.getheader("Cache-Control"), "no-store")
                    return res.read()
            finally:
                client.close()

        with patch.object(m, "API_PORT", api.server_port), patch.object(m, "FILES", self.folder):
            self.assertEqual(get("/"), web.page)
            get("/monitor.py", status=404)
            get("/snapshot?path=a", status=404)
            get("/snapshot", {"Host": "malicious.invalid"}, 403)
            get("/snapshot", {"Origin": "null"}, 403)
            get("/snapshot", {"Sec-Fetch-Site": "cross-site"}, 403)
            raw = get("/snapshot", {"Origin": f"http://127.0.0.1:{web.server_port}"})
            self.assertNotIn(b"99887", raw)
            self.assertNotIn(b"83317799", raw)
            snap = json.loads(raw)
            self.assertTrue(snap["health"])
            self.assertEqual(snap["coverageScope"], "all-sources")
            self.assertIn("combines all", snap["warnings"][0])
            self.assertEqual(len(snap["coverage"]), 1)
            self.assertEqual(snap["coverage"][0]["timeframe"], "M15")
            self.assertEqual([c["kind"] for c in snap["csv"]], ["GOLD", "EURUSD"])
            self.assertEqual(api.paths, ["/market-data/health", "/market-data/coverage"])
            api.good = False
            snap = json.loads(get("/snapshot"))
            self.assertFalse(snap["health"])
            self.assertNotIn("/not-allowed", api.paths)
            self.assertEqual(len(snap["csv"]), 2)

    def test_precise_coverage(self):
        item = dict(CANDLE, source="XM-MT5", server="XMGlobal-MT5 5")
        found, scope = m.coverage({"coverage": [item, dict(item, server="XMGlobal-MT5 9"), dict(item, source="x")]})
        self.assertEqual((len(found), scope), (1, m.SCOPED))
        for rows in [[item, item], [item, CANDLE], [dict(item, newestOpenTime=0)]]:
            with self.assertRaises(ValueError):
                m.coverage({"coverage": rows})

    def test_no_file_tricks(self):
        warnings = []
        self.eur.unlink()
        self.eur.symlink_to(self.gold)
        self.assertEqual(len(m.decisions(self.folder, warnings)), 1)
        self.assertTrue(warnings)
        linked = self.folder / "link"
        linked.symlink_to(self.folder)
        self.assertEqual(m.decisions(linked, []), [])
        self.eur.unlink()
        self.eur.write_bytes(b"x" * (m.LIMIT + 1))
        self.assertEqual(len(m.decisions(self.folder, [])), 1)
        self.eur.write_text("invalid header")
        self.assertEqual(len(m.decisions(self.folder, [])), 1)
        self.eur.rename(self.folder / "EurUsdFadeRf2Demo_8899_decisions.csv")
        self.assertEqual(m.decisions(self.folder, []), [])
        self.assertEqual(m.decisions(self.folder / "missing", []), [])


if __name__ == "__main__":
    unittest.main()
