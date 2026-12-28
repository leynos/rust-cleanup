"""Validate retained native commands independently from the execution port.

Only installed qualification uses this protocol check. It cannot authenticate a
producer or replace actual BDD assertions; its purpose is to reject omitted,
reordered and substituted evidence before a downloaded packet can qualify.
"""

import re
import typing as typ

from installed_wheel import require


def programmes(version: str, rows: list[dict]) -> dict[str, dict]:
    """Require one complete identity for each native programme.

    Returns
    -------
    dict
        For example, three Cargo rows cannot stand in for rustc and rustdoc.
    """
    # Deferred to preserve the established port's Cargo revision allowlist
    # without creating a second set of accepted versions or an import cycle.
    from test_installed_cargo_port import REVISIONS

    records = [row for row in rows if "program" in row]
    require(
        [row["program"] for row in records] == ["cargo", "rustc", "rustdoc"],
        "missing or repeated native programme",
    )
    provenance = [
        row["native_provenance"] for row in rows if "native_provenance" in row
    ]
    require(len(provenance) == 1, "missing native provenance")
    host = provenance[0]["toolchain"]["host"]
    return {
        row["program"]: _programme(row, version, host, REVISIONS[version])
        for row in records
    }


def _programme(row: dict, version: str, host: str, cargo_commit: str) -> dict:
    """Validate one observed programme before across-case comparison.

    Returns
    -------
    dict
        Its complete bounded version text and digest, for example rustdoc's.
    """
    name, text = row["program"], row.get("version")
    require(isinstance(text, str), "invalid native programme version")
    text = typ.cast("str", text)
    digest = row.get("digest")
    require(isinstance(digest, str), "invalid native programme digest")
    require(
        text.startswith(f"{name} {version} ")
        and re.fullmatch(r"[0-9a-f]{64}", typ.cast("str", digest)) is not None,
        "invalid native programme identity",
    )
    fields = dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)
    commit = fields.get("commit-hash", "")
    require(
        fields.get("release") == version
        and fields.get("host") == host
        and re.fullmatch(r"[0-9a-f]{40}", commit) is not None,
        "inconsistent native programme version",
    )
    if name == "cargo":
        require(commit.startswith(cargo_commit), "unqualified Cargo programme")
    return {"version": text, "digest": digest}


def commands(label: tuple[str, str], rows: list[dict]) -> None:
    """Check exact order, profile and fixed flags, including the clean repeat.

    For example, ten successful builds cannot qualify a build/check/test case.
    """
    version, vector = label
    programmes(version, rows)
    provenance = next(
        row["native_provenance"] for row in rows if "native_provenance" in row
    )
    host = provenance["toolchain"]["host"]
    profile = {
        "host": [],
        "check": [],
        "custom": ["--profile", "acceptance"],
        "triple": ["--target", host],
    }[vector]
    expected = [
        _arguments(word, vector, profile) for word in _sequence(version, vector)
    ]
    actual = [row["argv"] for row in rows if _cargo(row)]
    require(actual == expected, "incomplete or changed Cargo command evidence")


def _sequence(version: str, vector: str) -> list[str]:
    """Return the fixed workload order.

    Returns
    -------
    list[str]
        Check-only needs three calls; newest host cases include clean/rebuild.
    """
    if vector == "check":
        return ["check", "check", "build"]
    sequence = ["build", "check", "test", "build", "build"] * 2
    if vector == "host" and version in {"1.99.1", "1.100.1"}:
        sequence += ["clean", "build"]
    return sequence


def _arguments(word: str, vector: str, profile: list[str]) -> list[str]:
    """Bind one expected command to its fixed profile and native flags.

    Returns
    -------
    list[str]
        For example, clean has neither profile nor compilation flags.
    """
    arguments = ["cargo", word]
    if word in {"build", "check"} and vector != "check":
        arguments += ["--all-targets"]
    if word != "clean":
        arguments += profile
    arguments += ["--offline"]
    if word != "clean":
        arguments += ["-j1", "--message-format=json"]
    return arguments


def _cargo(row: dict) -> bool:
    """Validate a command before selecting workload calls.

    Returns
    -------
    bool
        Cargo version probes are not workload commands.
    """
    if "argv" not in row:
        return False
    argv = row["argv"]
    require(
        isinstance(argv, list)
        and bool(argv)
        and all(isinstance(word, str) for word in argv),
        "invalid command evidence",
    )
    require(
        type(row.get("status")) is int and row["status"] == 0,
        "failed native command evidence",
    )
    return argv[0] == "cargo" and "-vV" not in argv
