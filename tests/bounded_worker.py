"""Lend the two fixed OS witness workers a deadline and direct-child reaping.

Targets own any nested children, using original handles and finite alarms.
This parent helper stops only the multiprocessing child it created; it makes
no claim to contain arbitrary descendants or provide product supervision.
"""

import multiprocessing
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from multiprocessing.connection import Connection
    from multiprocessing.process import BaseProcess


def _result(worker: BaseProcess, reader: Connection, seconds: float) -> object:
    """Read evidence only after the original worker exits within its deadline.

    Returns
    -------
    object
        The fixed worker's IPC result, interpreted by its owning test.

    Raises
    ------
    RuntimeError
        If the child times out, fails, or returns no evidence.
    """
    worker.join(seconds)
    if worker.is_alive():
        message = "owned witness worker exceeded its outer deadline"
        raise RuntimeError(message)
    if worker.exitcode != 0:
        message = "owned witness worker failed"
        raise RuntimeError(message)
    if not reader.poll(0):
        message = "owned witness worker returned no evidence"
        raise RuntimeError(message)
    return reader.recv()


def _finish(worker: BaseProcess) -> None:
    """Retire only the direct child, bounding shutdown after a failed operation.

    Raises
    ------
    RuntimeError
        If that owned child cannot be reaped.
    """
    if worker.pid is None:
        worker.close()
        return
    if worker.is_alive():
        worker.kill()
        worker.join(2)
    if worker.is_alive():
        message = "owned witness worker could not be reaped"
        raise RuntimeError(message)
    worker.close()


def run(
    target: cabc.Callable[..., None],
    *,
    seconds: float,
    arguments: tuple = (),
    keywords: dict | None = None,
) -> object:
    """Run one of the two fixed witness targets with owned IPC and a deadline.

    For example, the descriptor trial can time out without hanging an executor
    during shutdown. No task receives another process's handle or scratch.

    Returns
    -------
    object
        Evidence only after successful child exit; failure never becomes data.
    """
    context = multiprocessing.get_context("spawn")
    reader, writer = context.Pipe(duplex=False)
    worker = context.Process(
        target=target,
        args=(writer, *arguments),
        kwargs=keywords or {},
    )
    try:
        worker.start()
        writer.close()
        return _result(worker, reader, seconds)
    finally:
        writer.close()
        reader.close()
        _finish(worker)
