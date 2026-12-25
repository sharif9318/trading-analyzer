"""Read-only local Trading Analyzer dashboard. Run with python3 monitor.py."""
import argparse
import csv
import datetime as dt
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import stat
import webbrowser

HOST = "127.0.0.1"
API_PORT = 3001
HTML = Path(__file__).resolve().with_name("TradingAnalyzer.html")
FILES = Path.home() / ("Library/Application Support/net.metaquotes.wine.metatrader5/"
                       "drive_c/Program Files/MetaTrader 5/MQL5/Files")
NAMES = {"GOLD": "Gold5ForestEmaDemo", "EURUSD": "EurUsdFadeRf2Demo"}
HEADERS = {
    "GOLD": ("model_id,entry_bar_seconds,first_seen_quote_ms,decision_quote_ms,direction,boundary,"
             "m15_atr14,breakout_atr,h1_ema_distance_atr,forest_score,cutoff,decision"),
    "EURUSD": ("signal_bar,entry_bar,symbol,side,ref_high,ref_low,overshoot,h1_dist,m15_atr14,"
               "prob,cutoff,decision,reason,entry_price,stop_price,tp_price,lots,order_ticket")
}
SCOPED = "XM-MT5 / XMGlobal-MT5 5"
AGGREGATE = "all-sources"
LIMIT = 2 * 1024 * 1024


def api(endpoint):
    """Direct loopback GET only. Ignore proxy configuration and never follow redirects."""
    if endpoint not in ("health", "coverage"):
        raise ValueError("Unsupported endpoint")
    conn = http.client.HTTPConnection(HOST, API_PORT, timeout=1.5)
    try:
        conn.request("GET", "/market-data/" + endpoint, headers={"Accept": "application/json"})
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError("API unavailable")
            body = response.read(LIMIT + 1)
            if len(body) > LIMIT:
                raise ValueError("API response too large")
            data = json.loads(body.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Unexpected API response")
            return data
    finally:
        conn.close()


def coverage(data):
    items = data["coverage"]
    if not isinstance(items, list) or not all(isinstance(r, dict) for r in items):
        raise ValueError("Invalid coverage")
    scoped = any("source" in r or "server" in r for r in items)
    output, keys = [], set()
    for row in items:
        symbol = row.get("symbol")
        tf = row.get("timeframe")
        if symbol not in NAMES or not isinstance(tf, str):
            continue
        if tf.startswith("PERIOD_"):
            tf = tf[7:]
        if tf not in ("M15", "H1", "H4"):
            continue
        if scoped:
            if not row.get("source") or not row.get("server"):
                raise ValueError("Incomplete broker identity")
            if row["source"] != "XM-MT5" or row["server"] != "XMGlobal-MT5 5":
                continue
        count, first, last = (row[k] for k in ("candleCount", "oldestOpenTime", "newestOpenTime"))
        if (any(type(x) is not int for x in (count, first, last))
                or not 0 < count <= 2**53 - 1 or not 0 < first <= last < 10**10
                or (symbol, tf) in keys):
            raise ValueError("Ambiguous coverage")
        keys.add((symbol, tf))
        output.append(dict(symbol=symbol, timeframe=tf, count=count, first=first, last=last))
    return output, SCOPED if scoped else AGGREGATE


def directory_fd(folder):
    """Follow the directory chain without following any symlinks on macOS."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for name in folder.absolute().parts[1:]:
            if name in (".", ".."):
                raise ValueError("Unsafe directory")
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def decision_text(fd, name, kind):
    """Limit reads to stable regular files. Strip account filenames and order tickets."""
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > LIMIT:
        raise ValueError("Unsupported file")
    with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), "rb") as file:
        before = os.fstat(file.fileno())
        if not os.path.samestat(info, before) or not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ValueError("File changed")
        raw = file.read(LIMIT + 1)
        after = os.fstat(file.fileno())
        if len(raw) > LIMIT or len(raw) != before.st_size or before.st_mtime_ns != after.st_mtime_ns:
            raise ValueError("File changed")
    text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    if "\x00" in text:
        raise ValueError("Invalid text")
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = next(reader, [])
    if header != HEADERS[kind].split(","):
        raise ValueError("Header mismatch")
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(header)
    keep = {"model_id", "entry_bar_seconds", "direction", "forest_score",
            "entry_bar", "symbol", "side", "prob", "cutoff", "decision", "reason"}
    for row in reader:
        if not row:
            continue
        if len(row) != len(header):
            raise ValueError("Incomplete row")
        writer.writerow([v if k in keep else "" for k, v in zip(header, row)])
    return out.getvalue()


def decisions(folder, warnings):
    found = []
    try:
        fd = directory_fd(folder)
    except (OSError, ValueError):
        warnings.append("MT5 Files folder unavailable. You can import the decision CSVs manually.")
        return []
    try:
        names = os.listdir(fd)
        for kind, prefix in NAMES.items():
            for name in names:
                match = re.fullmatch(prefix + r"_([0-9]+)_decisions\.csv", name)
                if match:
                    found.append((kind, match.group(1), name))
        if len({account for _, account, _ in found}) > 1:
            warnings.append("Multiple accounts found. Automatic import paused. Select files for one account manually.")
            return []
        records = []
        for kind in NAMES:
            choice = [name for k, _, name in found if k == kind]
            if not choice:
                warnings.append(kind + " decision CSV unavailable.")
                continue
            try:
                records.append({"kind": kind, "text": decision_text(fd, choice[0], kind)})
            except (OSError, ValueError, csv.Error):
                warnings.append(kind + " CSV skipped. Check the header, access and 2 MiB limit or retry after a write.")
        return records
    finally:
        os.close(fd)


def snapshot():
    warnings, error, healthy = [], None, False
    rows, scope = [], None
    exceptions = (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, RecursionError)
    try:
        status = api("health")
        healthy = status.get("status") == "ok" and status.get("database") == "connected"
        if not healthy:
            error = "Trading Analyzer did not confirm the database connection."
    except exceptions:
        error = "Local Trading Analyzer health unavailable on port 3001."
    try:
        rows, scope = coverage(api("coverage"))
        if scope == AGGREGATE:
            warnings.append("Coverage combines all sources and servers per symbol and timeframe in this API version.")
    except exceptions:
        warnings.append("Database coverage unavailable or invalid.")
    try:
        logs = decisions(FILES, warnings)
    except OSError:
        logs = []
        warnings.append("Cannot read MT5 folder. Import the decision CSVs manually.")
    return dict(health=healthy, checkedAt=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                error=error, coverage=rows, coverageScope=scope, csv=logs, warnings=warnings)


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def reply(self, status, mime, body):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; connect-src 'self'; "
                         "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; "
                         "font-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        authority = HOST + ":" + str(self.server.server_port)
        origins = self.headers.get_all("Origin", [])
        if (self.headers.get_all("Host", []) != [authority] or origins not in ([], ["http://" + authority])
                or self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin")):
            self.reply(403, "text/plain", b"Local dashboard only")
        elif self.path in ("/", "/TradingAnalyzer.html"):
            self.reply(200, "text/html", self.server.page)
        elif self.path == "/snapshot":
            self.reply(200, "application/json", json.dumps(snapshot(), allow_nan=False).encode("utf-8"))
        else:
            self.reply(404, "text/plain", b"Not found")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="Print the URL without opening the browser.")
    args = parser.parse_args()
    if not HTML.is_file() or HTML.is_symlink():
        raise SystemExit("Keep TradingAnalyzer.html in the same folder as monitor.py.")
    with ThreadingHTTPServer((HOST, 0), Handler) as server:
        server.page = HTML.read_bytes()
        url = f"http://{HOST}:{server.server_port}/"
        print(f"Open {url} on this Mac. Press Ctrl+C here to stop.", flush=True)
        if not args.no_browser:
            try:
                webbrowser.open_new_tab(url)
            except (OSError, webbrowser.Error):
                pass
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
