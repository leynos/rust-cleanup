#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.14,<3.15"
# dependencies = ["cyclopts>=5.9,<6", "cuprum>=0.1.0,<0.2", "pytest"]
# ///
"""Qualify an installed candidate using the locked project's test interpreter.

Use ``uv run --frozen --python 3.14 python tests/installed_qualification.py``.
The project environment supplies the full locked BDD harness; the inline
metadata states the CLI's own dependencies rather than a second test lock.
"""

import importlib
import os
import sys
import time
import typing as typ
from pathlib import Path

import cyclopts

ROOT = Path(__file__).resolve().parents[1]
app = cyclopts.App()


@app.default
def main(
    source: str,
    *,
    phase: typ.Literal[
        "survey", "run", "publish", "capability", "publish-capability"
    ] = "run",
) -> None:
    """Run one explicit qualification phase for an exact commit.

    For example, survey admits the hosted environment before provisioning; it
    never selects a native test or accepts arbitrary paths or commands.

    Raises
    ------
    ValueError
        If this is not the locked project interpreter.
    """
    if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        message = "use the locked project Python through uv run --frozen"
        raise ValueError(message)
    os.umask(0o077)
    sys.path.insert(0, str(ROOT))
    lane = importlib.import_module("installed_lane_run")
    actions = {
        "survey": lane.record_preflight,
        "run": lane.execute,
        "publish": lane.publish,
    }
    if phase in {"capability", "publish-capability"}:
        capability = importlib.import_module("managed_capability")
        actions.update({
            "capability": capability.execute,
            "publish-capability": capability.publish,
        })
    result = actions[phase](source, dict(os.environ), clock=time.time)
    print(result)


if __name__ == "__main__":
    app()
