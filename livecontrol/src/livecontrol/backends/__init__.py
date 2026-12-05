"""Composition of the production Live backend."""

from contextlib import AbstractContextManager

from ..backend import Backend


def open_backend(timeout: float) -> AbstractContextManager[Backend]:
    from .abletonosc import AbletonOSC

    return AbletonOSC.connect(timeout)
