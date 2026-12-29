"""Exercise bounded installed-command streams with real child processes.

These controls call installed_capture through the existing output re-exports.
They cover byte limits, strict decoding, simultaneous streams and deadlines;
they do not replace the separate installed Cargo recovery witness.
"""

import sys
import typing as typ

import installed_wheel as wheel
import pytest

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_intermediate_capture_refuses_real_child_overflow(
    tmp_path: Path, stream: str
) -> None:
    """Outer log budgets cannot hide an overflowing intermediate command."""
    script = f"import sys; sys.{stream}.write('x' * (1024**2 + 1))"
    with pytest.raises(ValueError, match="command capture overflow"):
        wheel.checked(tmp_path, wheel.SYSTEM, sys.executable, "-I", "-c", script)


def test_bounded_capture_keeps_separate_actual_streams(tmp_path: Path) -> None:
    """Successful bounded commands retain stdout, stderr and the actual status."""
    result = wheel.checked(
        tmp_path,
        wheel.SYSTEM,
        sys.executable,
        "-I",
        "-c",
        "import sys; print('output'); print('diagnostic', file=sys.stderr)",
    )
    assert (result.exit_code, result.stdout, result.stderr) == (
        0,
        "output\n",
        "diagnostic\n",
    ), result


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_exact_capture_limit_without_newlines_is_valid(
    tmp_path: Path, stream: str
) -> None:
    """Both streams accept the exact byte budget rather than an off-by-one cap."""
    result = wheel.checked(
        tmp_path,
        wheel.SYSTEM,
        sys.executable,
        "-I",
        "-c",
        f"import sys; sys.{stream}.write('x' * 1024**2)",
    )
    assert len(getattr(result, stream)) == 1024**2, (
        "Both streams accept the exact byte budget rather than an off-by-one cap."
    )


def test_both_streams_decode_split_utf8_independently(tmp_path: Path) -> None:
    """Actual echo reads may split a valid multibyte codepoint on either pipe."""
    script = (
        "import os,time; [(os.write(fd,bytes([b])),time.sleep(.02"
        ")) for b in '€'.encode() for fd in (1,2)]"
    )
    result = wheel.checked(tmp_path, wheel.SYSTEM, sys.executable, "-I", "-c", script)
    assert result.stdout == result.stderr == "€", (
        "split UTF-8 did not preserve both streams"
    )


@pytest.mark.parametrize("raw", ["b'\\xff'", "b'\\xe2'"])
def test_invalid_or_incomplete_utf8_cannot_qualify(tmp_path: Path, raw: str) -> None:
    """Malformed input and a truncated final codepoint retain no success claim."""
    with pytest.raises(UnicodeDecodeError):
        wheel.checked(
            tmp_path,
            wheel.SYSTEM,
            sys.executable,
            "-I",
            "-c",
            f"import os; os.write(1,{raw})",
        )


def test_simultaneous_stream_overflow_is_refused(tmp_path: Path) -> None:
    """Both pipes are drained without retaining either oversized output."""
    script = (
        "import os,threading; t=threading.Thread(target=os.write,"
        "args=(2,b'e'*(1024**2+1))); t.start(); os.write(1,b'o'*("
        "1024**2+1)); t.join()"
    )
    with pytest.raises(ValueError, match="command capture overflow"):
        wheel.checked(tmp_path, wheel.SYSTEM, sys.executable, "-I", "-c", script)


def test_capture_preserves_the_actual_pid(tmp_path: Path) -> None:
    """Replacing captured fields retains the subprocess's identity and status."""
    result = wheel.checked(
        tmp_path,
        wheel.SYSTEM,
        sys.executable,
        "-I",
        "-c",
        "import os; print(os.getpid())",
    )
    assert result.pid > 0, (
        "Replacing captured fields retains the subprocess's identity and status."
    )
    assert int(result.stdout or "0") == result.pid, (
        "Replacing captured fields retains the subprocess's identity and status."
    )


def test_capture_keeps_the_existing_command_deadline(tmp_path: Path) -> None:
    """Bounded sinks do not replace or extend the established timeout path."""
    from cuprum import ExecutionContext, sh
    from installed_lane_output import captured

    command = sh.make(wheel.ENV, catalogue=wheel.CATALOGUE)(
        "-i", sys.executable, "-I", "-c", "import time; time.sleep(10)"
    )
    with pytest.raises(TimeoutError):
        captured(command, ExecutionContext(cwd=tmp_path), seconds=0.1)


def test_line_observers_refuse_before_starting_a_child(tmp_path: Path) -> None:
    """A line callback cannot reintroduce an unbounded partial-line buffer."""
    from cuprum import observe

    with (
        observe(lambda _event: None),
        pytest.raises(ValueError, match="unbounded qualification line observer"),
    ):
        wheel.checked(
            tmp_path, wheel.SYSTEM, sys.executable, "-I", "-c", "print('must not run')"
        )


def test_split_decoder_does_not_depend_on_echo_read_boundaries() -> None:
    """Forced one-byte reads preserve an incomplete codepoint until its suffix."""
    import io

    from installed_utf8 import Echo

    with io.StringIO() as stream:
        echo = Echo(stream)
        for byte in "€".encode():
            assert echo.buffer.write(bytes([byte])) == 1, "one byte was not consumed"
            echo.buffer.flush()
        echo.buffer.finish()
        assert stream.getvalue() == "€", "split UTF-8 bytes were not reassembled"
