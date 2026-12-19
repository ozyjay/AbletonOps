"""Keep OpenCode in the receipt guest while a scoped host supplies MCP results."""

import builtins
import json
import socket
import socketserver
import sys
from pathlib import Path
from threading import Lock, Thread
from unittest.mock import patch

import guest
import receipt_guest
from competency_replay import Trial
from receipt_handoff import INSPECT, PREVIEW

RPC = "/tmp/receipt-host.sock"
EXCHANGE = Lock()


class HostClient(socketserver.StreamRequestHandler):
    def handle(self):
        request = json.loads(self.rfile.readline())
        with EXCHANGE:
            guest.emit(host_tool=request)
            reply = builtins.input()
        self.wfile.write((reply + "\n").encode())


class Provider(guest.Provider):
    def do_POST(self):
        with EXCHANGE:
            super().do_POST()


class HostTransport(Trial):
    def recorded_mcp(self, name, args, commands):
        request = {"name": name, "arguments": args}
        if name == INSPECT and self.checking_preview:
            request["purpose"] = "preview_preflight"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.connect(RPC)
            sock.sendall((json.dumps(request) + "\n").encode())
            with sock.makefile("rb") as stream:
                reply = json.loads(stream.readline())
        commands.extend(reply["commands"])
        return reply["result"]


class HostTrial(receipt_guest.GatedTrial, HostTransport):
    checking_preview = False

    def recorded_mcp(self, name, args, commands):
        self.checking_preview = name == PREVIEW
        try:
            return super().recorded_mcp(name, args, commands)
        finally:
            self.checking_preview = False


def run():
    with socketserver.UnixStreamServer(RPC, HostClient) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(guest, "Provider", Provider), patch.object(receipt_guest, "__file__", __file__):
                receipt_guest.run()
        finally:
            server.shutdown()
    Path(RPC).unlink()


if __name__ == "__main__":
    if len(sys.argv) == 3:
        # The operator's source review is configured on the host bridge only.
        with patch.object(guest, "Trial", HostTrial), patch.object(guest, "reviewed_trial", return_value=None):
            guest.serve(*sys.argv[1:])
    else:
        run()
