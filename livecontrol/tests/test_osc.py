import json
from pathlib import Path
import socket
import struct
import threading
import unittest
from unittest.mock import patch

from livecontrol import osc


class OSCWire(unittest.TestCase):
    def test_literal_wire_vectors_encode_and_decode(self):
        fixtures = Path(__file__).with_name("fixtures") / "osc-wire.json"
        for vector in json.loads(fixtures.read_text(encoding="utf-8")):
            with self.subTest(vector=vector["id"]):
                raw = bytes.fromhex(vector["hex"])
                args = tuple(vector["arguments"])
                address, decoded = osc.decode(raw)
                self.assertEqual(address, vector["address"])
                self.assertEqual(decoded, args)
                self.assertEqual(tuple(map(type, decoded)), tuple(map(type, args)))
                if vector["outgoing"]:
                    self.assertEqual(osc.encode(address, args), raw)

    def test_rejects_malformed_wire_data(self):
        for reason, packet in (
            ("truncated argument", "2f780000 2c690000 0102"),
            ("missing string padding", "2f780000 2c730000 6100"),
            ("nonzero padding", "2f780078 2c000000"),
            ("unknown tag", "2f780000 2c710000"),
            ("trailing data", "2f780000 2c000000 00000000"),
            ("invalid UTF-8", "2fff0000 2c000000"),
            ("missing address slash", "78000000 2c000000"),
        ):
            with self.subTest(reason=reason), self.assertRaises((ValueError, struct.error)):
                osc.decode(bytes.fromhex(packet))

    def test_datagram_limit_includes_osc_padding(self):
        largest = osc.encode("/x", ("a" * 65495,))
        self.assertEqual(len(largest), 65504)
        self.assertEqual(osc.decode(largest), ("/x", ("a" * 65495,)))
        with self.assertRaises(osc.LiveControlError) as error:
            osc.encode("/x", ("a" * 65496,))
        self.assertEqual(error.exception.code, "packet_too_large")

    def test_raw_replies_must_match_sender_address_and_integer_echo(self):
        request = bytes.fromhex("2f6563686f000000 2c690000 00000001")
        replies = (
            (False, "2f6563686f000000 2c696900 00000001 00000063"),  # correct echo from the wrong port
            (True, "2f6f746865720000 2c696900 00000001 00000061"),   # wrong address
            (True, "2f6563686f000000 2c546900 00000060"),            # True compares equal to 1 in Python
            (True, "2f6563686f000000 2c666900 3f800000 00000059"),   # so does 1.0
            (True, "2f6563686f000000 2c696900 00000002 00000058"),  # stale index
            (True, "2f6563686f000000 2c696900 00000001 0000002a"),
        )
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as source, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as stray:
            source.bind((osc.HOST, 0))
            stray.bind((osc.HOST, 0))
            source.settimeout(1)
            packets = []

            def serve():
                raw, recipient = source.recvfrom(1024)
                packets.append(raw)
                for use_correct_socket, raw_hex in replies:
                    (source if use_correct_socket else stray).sendto(bytes.fromhex(raw_hex), recipient)

            with patch.multiple(osc, COMMAND_PORT=source.getsockname()[1], REPLY_PORT=0), osc.Connection(1) as connection:
                worker = threading.Thread(target=serve)
                worker.start()
                try:
                    self.assertEqual(connection.request("/echo", 1, echo=(1,)), (42,))
                finally:
                    worker.join()
                self.assertEqual(packets, [request])

    def test_malformed_packets_do_not_reset_original_timeout(self):
        connection = osc.Connection(1)
        with patch.object(osc.time, "monotonic", side_effect=[0, 0, 0.25, 0.75, 1.0]), patch.object(connection, "send") as send:
            connection.socket = unittest.mock.Mock()
            connection.socket.recvfrom.return_value = (b"\xff", (osc.HOST, osc.COMMAND_PORT))
            with self.assertRaises(osc.LiveControlError) as error:
                connection.request("/echo", 1, echo=(1,))
            self.assertEqual(error.exception.code, "timeout")
            self.assertEqual([call.args[0] for call in connection.socket.settimeout.call_args_list], [1, 0.75, 0.25])
            send.assert_called_once()
