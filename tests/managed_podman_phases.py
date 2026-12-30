"""Bind live pilot transitions to synchronized journal and receipt prefixes.

Only the live coordinating session may retain a Chain. There is no constructor
from stored bytes. The fixed worker owns observation and retirement, and this
metadata layer alone cannot certify an engine result.
"""

import os
import typing as typ

import managed_podman_contract as contract
import managed_podman_journal as journal
from installed_contract import require
from installed_lane_output import record
from installed_lane_results import small
from installed_wheel import identity

from rust_cleanup import bounded_reads

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from managed_podman_worker import Admission

_PHASES = ("inputs", "base", "derived", "created", "lifecycle")


def require_next(prefix: tuple[str, ...], requested: str) -> None:
    """Reject missing, repeated or reordered operations before calling a worker."""
    require(
        len(prefix) < len(_PHASES)
        and (*prefix, requested) == _PHASES[: len(prefix) + 1],
        "wrong pilot phase",
    )


class Creation(typ.NamedTuple):
    """Keep the full container ID distinct from the compared packet digest."""

    container: str
    report: str


class Chain:
    """One in-memory attempt, bound to a single controller for creation."""

    def __init__(
        self,
        held: journal._Journal,
        root: Path,
        intent: dict,
        *,
        supervised: bool = False,
    ) -> None:
        """Reserve an empty private receipt directory before publishing intent."""
        self._supervised = supervised
        self.root = root
        self.directory = identity(root, private=True)
        self.held = held
        self.history: dict[str, str] = {}
        self.dispatching: str | None = None
        self.current_worker: Admission | None = None
        self.spent = True
        self.object_id: str | None = None
        self._inventory()
        self.attempt = held.begin(intent)
        found, self.digest = held._read_intent(self.attempt)
        require(found == intent, "changed pilot intent")
        self.spent = False

    def _inventory(self) -> None:
        """Check the exact set before reading a bounded number of records."""
        require(
            identity(self.root, private=True) == self.directory,
            "different receipt root",
        )
        entries = bounded_reads.scan_entries(self.root, len(_PHASES) + 1)
        require(
            {entry.name for entry in entries}
            == {f"{key}.json" for key in self.history},
            "different receipt inventory",
        )

    def _journal(self, held: journal._Journal) -> None:
        """Reject stray creation, premature retirement and mismatched ID files."""
        require(held.directory == self.held.directory, "different journal")
        _, digest = held._read_intent(self.attempt)
        require(digest == self.digest, "changed pilot intent")
        directory = held.root / self.attempt
        created = directory / "created.json"
        cid = directory / "container.id"
        if self.object_id is None:
            require(
                not os.path.lexists(created) and not os.path.lexists(cid),
                "stray creation",
            )
        else:
            original, _ = journal._read(created)
            contract.created(original, self.attempt, digest)
            contract.object_id(original["id"], self.object_id)
            if os.path.lexists(cid):
                journal._regular(cid)
                contract.object_id(
                    small(cid, 65).decode("ascii").removesuffix("\n"), self.object_id
                )
        if "lifecycle" not in self.history:
            require(
                not any(
                    os.path.lexists(directory / key) for key in journal._RETIREMENTS
                ),
                "early retirement",
            )
        held.pending()

    def _check(self, held: journal._Journal) -> None:
        """Bind each historical digest to the bytes read at successful return."""
        self._journal(held)
        self._inventory()
        for name, expected in self.history.items():
            _, digest = journal._read(self.root / f"{name}.json")
            require(digest == expected, "changed pilot receipt")

    def _result(self, name: str, result: str | Creation) -> dict[str, str]:
        """Check the callback against the admission before publishing any ID.

        Returns
        -------
        dict[str, str]
            The phase fields, including the report for supervised creation.

        Raises
        ------
        ValueError
            The supervised callback returned an ID without its report.
        """
        if name == "created" and self._supervised:
            if not isinstance(result, Creation):
                message = "missing creation report"
                raise ValueError(message)
            require(
                self.current_worker is not None
                and self.current_worker.creation == result
                and contract._hex(result.container, 64)
                and contract._hex(result.report, 64),
                "wrong creation report",
            )
            return {"result": result.container, "report": result.report}
        require(contract._hex(result, 64), "incomplete observation digest or ID")
        return {"result": typ.cast("str", result)}

    def advance(self, name: str, operation: cabc.Callable[[], str | Creation]) -> None:
        """Consume once before dispatch. A failed callback or sync stays spent."""
        require(not self.spent, "spent pilot operation")
        require_next(tuple(self.history), name)
        self.spent = True
        self._check(self.held)
        journal._lease(self.held.root, self.held.clock(), recovery=False)
        self.dispatching = name
        try:
            result = operation()
            require(
                not self._supervised or self.current_worker is not None,
                "missing pilot admission",
            )
            if self.current_worker is not None:
                self.current_worker.finish()
            fields = self._result(name, result)
        finally:
            self.dispatching = None
            self.current_worker = None
        if name == "created":
            self.held.created(self.attempt, fields["result"])
            self.object_id = fields["result"]
        self._check(self.held)
        previous = next(reversed(self.history.values()), self.digest)
        value = {
            "attempt": self.attempt,
            "intent": self.digest,
            "previous": previous,
            "phase": name,
            **fields,
        }
        path = self.root / f"{name}.json"
        record(path, value, should_sync=True)
        found, digest = journal._read(path)
        require(found == value, "different pilot observation")
        self.history[name] = digest
        self._check(self.held)
        self.spent = False

    def verify(self, held: journal._Journal) -> None:
        """Require a complete live chain before independent retirement inspection."""
        require(
            not self.spent and tuple(self.history) == _PHASES,
            "incomplete pilot lifecycle",
        )
        self._check(held)
