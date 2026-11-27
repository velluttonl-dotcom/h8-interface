"""Stand-in for the BooKoo helper, for the browser build.

On the machine a small C program talks to the Bluetooth scale and serves
http://127.0.0.1:8765 — the UI polls /weight, zeroes with /tare, and keeps its
history, profile shapes and settings in /kv/<name>. A browser has neither the
dongle nor that program, so the Scale panel reads "service not running" and
nothing is remembered between reloads.

This serves the same endpoints with a simulated scale:

  GET  /weight       the reading, in the helper's own JSON shape
  GET  /tare         zero it
  GET  /kv/<name>    read a stored document     (simdata/kv/<name>.json)
  POST /kv/<name>    write one
  POST /log/<name>   append a log line          (simdata/<name>.log)

The weight follows the shot the UI is actually running: the UI logs pour.start
and pour.end to /log/templog, so those lines start and stop the pour here. The
cup fills at a believable rate, with the first drops arriving late, the way a
real basket behaves.

    python3 scale_sim.py [port]        # default 8765
"""
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'simdata')
KV = os.path.join(DATA, 'kv')

FLOW_GS = 1.9           # grams per second once the cup is filling
FIRST_DROPS_S = 3.0     # dead time before anything reaches the cup
MAX_POUR_S = 120.0      # a missed pour.end must not fill the cup for ever


class Scale:
    """A scale that fills while the UI says a shot is running."""

    def __init__(self):
        self.lock = threading.Lock()
        self.weight = 0.0
        self.flow = 0.0
        self.seq = 1
        self.pour_started = 0.0     # 0 when idle
        self.at_start = 0.0

    def pour(self, on):
        with self.lock:
            if on and not self.pour_started:
                self.pour_started = time.time()
                self.at_start = self.weight
            elif not on:
                self.pour_started = 0.0
                self.flow = 0.0

    def tare(self):
        with self.lock:
            self.weight = 0.0
            self.at_start = 0.0
            if self.pour_started:
                self.pour_started = time.time()
            self.seq += 1

    def read(self):
        with self.lock:
            if self.pour_started:
                t = time.time() - self.pour_started - FIRST_DROPS_S
                if t > MAX_POUR_S:          # nobody pours for two minutes
                    self.pour_started = 0.0
                    self.flow = 0.0
                elif t > 0:
                    # ease in over the first second, then steady
                    ramp = min(1.0, t)
                    self.weight = self.at_start + FLOW_GS * (t - 0.5 * ramp * ramp)
                    self.flow = FLOW_GS * ramp
            self.seq += 1
            return {
                'connected': True,
                'seq': self.seq,
                'age_ms': 40,
                'weight': round(self.weight, 1),
                'flow': round(self.flow, 1),
                'state': 'connected',
                'adapter': True,
                'auto': True,
                'name': 'BooKoo Themis (simulated)',
                'battery': 82,
                'adverts': 14,
                'heard': 1,
                'near': '',
                'mfr': 93,          # Realtek, as on the machine
                'fw': 1,
                'genuine': 1,
            }


SCALE = Scale()
POUR_START = re.compile(r'\bpour\.start\b')
POUR_END = re.compile(r'\bpour\.end\b')


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):          # keep the console quiet
        pass

    def _send(self, code, body=b'', ctype='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        # the page is served from another port, so the browser needs these
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(204)

    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/weight':
            self._send(200, json.dumps(SCALE.read()).encode())
        elif path == '/tare':
            SCALE.tare()
            self._send(200, b'{"ok":1}')
        elif path.startswith('/kv/'):
            f = os.path.join(KV, os.path.basename(path[4:]) + '.json')
            if os.path.exists(f):
                self._send(200, open(f, 'rb').read())
            else:
                self._send(404, b'')
        else:
            self._send(404, b'')

    def do_POST(self):
        path = self.path.split('?')[0]
        n = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(n) if n else b''
        if path.startswith('/kv/'):
            os.makedirs(KV, exist_ok=True)
            f = os.path.join(KV, os.path.basename(path[4:]) + '.json')
            tmp = f + '.tmp'
            with open(tmp, 'wb') as fh:
                fh.write(body)
            os.replace(tmp, f)
            self._send(200, b'{"ok":1}')
        elif path.startswith('/log/'):
            os.makedirs(DATA, exist_ok=True)
            text = body.decode('utf-8', 'replace')
            with open(os.path.join(DATA, os.path.basename(path[5:]) + '.log'), 'a') as fh:
                fh.write(text)
            # the UI's own log tells us when the pump is running
            if POUR_END.search(text):
                SCALE.pour(False)
            elif POUR_START.search(text):
                SCALE.pour(True)
            self._send(200, b'{"ok":1}')
        else:
            self._send(404, b'')


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    os.makedirs(KV, exist_ok=True)
    print('scale + storage on http://127.0.0.1:%d  (data in %s)' % (port, DATA))
    ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()


if __name__ == '__main__':
    main()
