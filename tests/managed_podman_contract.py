"""Validate closed pilot ownership records without granting engine authority.

The bounded runner must supply actual observations. These pure checks reject
conflicting records; literal flags or a copied environment are not admission.
"""

import re

from installed_contract import require


def _hex(value: object, length: int) -> bool:
    """Recognize one complete lower-case identity, never a suffix or prefix.

    Returns
    -------
    bool
        For example, an empty string cannot stand for a full container ID.
    """
    return (
        isinstance(value, str)
        and re.fullmatch(rf"[0-9a-f]{{{length}}}", value) is not None
    )


def object_id(value: object, expected: str) -> None:
    """Require the exact full original container identity.

    For example, another valid 64-character ID cannot name the owned object.
    """
    require(
        _hex(value, 64) and _hex(expected, 64) and value == expected,
        "different pilot object identity",
    )


def intent(value: dict) -> None:
    """Require one closed source/engine/image intent before any creation.

    For example, the name must contain this attempt's complete token.
    """
    require(
        set(value)
        == {
            "version",
            "kind",
            "attempt",
            "name",
            "source",
            "engine",
            "image",
        },
        "unknown pilot intent fields",
    )
    require(
        type(value["version"]) is int and value["version"] == 1,
        "unsupported pilot intent version",
    )
    require(value["kind"] == "podman-pilot", "wrong pilot evidence kind")
    require(
        _hex(value["attempt"], 32)
        and _hex(value["source"], 40)
        and _hex(value["engine"], 64)
        and _hex(value["image"], 64),
        "incomplete pilot intent identity",
    )
    require(value["name"] == "rc-pilot-" + value["attempt"], "different pilot name")


def created(value: dict, attempt: str, intent_digest: str) -> None:
    """Bind the engine's full object ID to these original intent bytes.

    For example, changing source or engine facts invalidates an old record.
    """
    require(set(value) == {"attempt", "id", "intent"}, "unknown pilot creation fields")
    require(
        value["attempt"] == attempt
        and value["intent"] == intent_digest
        and _hex(value["id"], 64),
        "different pilot creation identity",
    )


def retirement(value: dict, original: dict) -> None:
    """Require matched identity and known absence after creation quiescence.

    For example, absence without creator quiescence remains unresolved.
    """
    require(
        set(value) == {*original, "absent", "quiescent"},
        "unknown pilot retirement fields",
    )
    require(
        all(value[key] == item for key, item in original.items()),
        "different pilot retirement identity",
    )
    require(
        value["absent"] is True and value["quiescent"] is True,
        "unresolved pilot retirement",
    )
