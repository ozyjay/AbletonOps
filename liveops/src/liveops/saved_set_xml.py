"""Stream the compressed XML in a saved Ableton Set."""

import gzip
from xml.etree import ElementTree
from zlib import error as CompressionError


class SavedSetXmlError(Exception):
    pass


def parse_saved_set(path, target):
    parser = ElementTree.XMLParser(target=target)
    try:
        with gzip.open(path, "rb") as stream:
            while chunk := stream.read(64 * 1024):
                parser.feed(chunk)
            return parser.close()
    except (ElementTree.ParseError, gzip.BadGzipFile, EOFError, CompressionError, LookupError) as error:
        raise SavedSetXmlError("The file is not a complete saved Ableton Set.") from error
