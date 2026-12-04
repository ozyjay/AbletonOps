"""The OSC message types and fixed-port request protocol used by AbletonOSC."""

import errno
import os
import socket
import struct
import time

HOST = "127.0.0.1"
COMMAND_PORT = int(os.environ.get("LIVECONTROL_COMMAND_PORT", "11000"))
REPLY_PORT = int(os.environ.get("LIVECONTROL_REPLY_PORT", "11001"))
MAX_DATAGRAM = 65507


class LiveControlError(Exception):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.details = details


def _encode_string(value):
    data = value.encode("utf-8") + b"\0"
    return data + b"\0" * (-len(data) % 4)


def encode(address, args=()):
    tags = [","]
    parts = []
    for arg in args:
        if type(arg) is bool:
            tags.append("T" if arg else "F")
        elif type(arg) is int:
            tags.append("i")
            parts.append(struct.pack(">i", arg))
        elif type(arg) is float:
            tags.append("f")
            parts.append(struct.pack(">f", arg))
        elif isinstance(arg, str):
            tags.append("s")
            parts.append(_encode_string(arg))
        elif arg is None:
            tags.append("N")
        else:
            raise TypeError(f"Unsupported OSC value {arg!r}")
    data = b"".join([_encode_string(address), _encode_string("".join(tags)), *parts])
    if len(data) > MAX_DATAGRAM:
        raise LiveControlError("packet_too_large", "The OSC message exceeds one UDP datagram.")
    return data


def _decode_string(data, offset):
    end = data.index(0, offset)
    next_offset = (end + 4) & ~3
    if next_offset > len(data) or any(data[end:next_offset]):
        raise ValueError("Invalid OSC string padding")
    return data[offset:end].decode("utf-8"), next_offset


def decode(data):
    address, offset = _decode_string(data, 0)
    tags, offset = _decode_string(data, offset)
    if not address.startswith("/") or not tags.startswith(","):
        raise ValueError("Invalid OSC message")
    args = []
    for tag in tags[1:]:
        if tag == "s":
            value, offset = _decode_string(data, offset)
        elif tag in "ifdh":
            fmt = ">" + {"i": "i", "f": "f", "d": "d", "h": "q"}[tag]
            value = struct.unpack_from(fmt, data, offset)[0]
            offset += struct.calcsize(fmt)
        elif tag in "TFN":
            value = {"T": True, "F": False, "N": None}[tag]
        else:
            raise ValueError(f"Unsupported OSC type {tag!r}")
        args.append(value)
    if offset != len(data):
        raise ValueError("Unexpected OSC data")
    return address, tuple(args)


class Connection:
    def __init__(self, timeout):
        self.timeout = timeout

    def __enter__(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            self.socket.bind((HOST, REPLY_PORT))
        except OSError as error:
            self.socket.close()
            if error.errno == errno.EADDRINUSE or getattr(error, "winerror", None) in (10013, 10048):
                raise LiveControlError(
                    "reply_port_busy",
                    f"UDP reply port {REPLY_PORT} is unavailable. Close other OSC clients using it.",
                ) from error
            raise
        return self

    def __exit__(self, *_):
        self.socket.close()

    def send(self, packet):
        try:
            self.socket.sendto(packet, (HOST, COMMAND_PORT))
        except OSError as error:
            raise LiveControlError("osc_io", f"Could not send to AbletonOSC ({error}).") from error

    def request(self, address, *args, echo=()):
        self.send(encode(address, args))
        deadline = time.monotonic() + self.timeout
        while (remaining := deadline - time.monotonic()) > 0:
            self.socket.settimeout(remaining)
            try:
                packet, sender = self.socket.recvfrom(MAX_DATAGRAM)
            except TimeoutError:
                break
            except OSError as error:
                # Windows can deliver an ICMP port-unreachable as a socket reset.
                if getattr(error, "winerror", None) == 10054:
                    break
                raise LiveControlError("osc_io", f"Could not receive from AbletonOSC ({error}).") from error
            if sender != (HOST, COMMAND_PORT):
                continue
            try:
                reply, values = decode(packet)
            except (ValueError, struct.error):
                continue
            if reply == "/live/error":
                message = values[0] if values else "See the AbletonOSC log."
                raise LiveControlError("abletonosc_error", f"AbletonOSC reported an error ({message}).")
            indices = values[:len(echo)]
            if reply == address and indices == echo and all(type(i) is int for i in indices):
                return values[len(echo):]
        raise LiveControlError(
            "timeout",
            f"No AbletonOSC reply for {address}. Check that Live is open and AbletonOSC "
            "is selected under Settings > Link, Tempo & MIDI > Control Surface.",
        )
