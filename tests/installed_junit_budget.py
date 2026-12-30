"""Bound fields retained by the pinned qualification-only pytest XML adapter.

The adapter guards pytest-owned report data, not arbitrary plugin allocation.
Unknown objects, deep trees and excess fields refuse before serialization.
"""

import collections.abc as cabc
import dataclasses
from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - construction/inspection only

from installed_wheel import require

FIELD_LIMIT = 256 * 1024
DEPTH_LIMIT = 16
FIELD_COUNT = 20_000
CONTAINER_LIMIT = 2000


@dataclasses.dataclass(slots=True)
class Budget:
    """Charge bounded UTF-8 fields and XML escaping before retaining a report."""

    limit: int
    used: int = 0
    fields: int = 0

    def add(self, value: object, depth: int = 0) -> None:
        """Refuse unsupported or excessive structures without converting them.

        For example, an arbitrary property's __str__ is never invoked.
        """
        self.fields += 1
        require(
            depth <= DEPTH_LIMIT and self.fields <= FIELD_COUNT,
            "JUnit structure overflow",
        )
        match value:
            case None | bool() | int() | float():
                self.used += 32
            case str():
                require(len(value) <= FIELD_LIMIT, "JUnit field overflow")
                self.used += len(value.encode()) + sum(
                    value.count(character) * overhead
                    for character, overhead in (("&", 4), ("<", 3), (">", 3), ('"', 5))
                )
            case _:
                for item in _children(value):
                    self.add(item, depth + 1)
        require(self.used <= self.limit, "JUnit aggregate overflow")


def _children(value: object) -> cabc.Iterator[object]:
    """Inspect only the pinned report's supported containers.

    Yields
    ------
    object
        Bounded constituent fields; unknown objects are never formatted.

    Raises
    ------
    ValueError
        If a field has an unsupported type.
    """
    match value:
        case Element():
            require(len(value) <= CONTAINER_LIMIT, "JUnit element overflow")
            yield from (value.tag, value.attrib, value.text, value.tail)
            yield from value
        case cabc.Mapping():
            require(len(value) <= CONTAINER_LIMIT, "JUnit mapping overflow")
            for key, item in value.items():
                yield key
                yield item
        case list() | tuple():
            require(len(value) <= CONTAINER_LIMIT, "JUnit sequence overflow")
            yield from value
        case _ if type(value).__module__ == "_pytest._code.code":
            yield vars(value)
        case _:
            message = "unsupported JUnit field"
            raise ValueError(message)
