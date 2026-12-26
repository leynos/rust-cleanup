"""What ``shown`` guarantees for any text and output encoding."""

import io
import sys

from hypothesis import example, given
from hypothesis import strategies as st

from rust_cleanup.render import shown

ENCODINGS = st.sampled_from(["ascii", "latin-1", "utf-8"])
# Every code point, surrogates included, with those that matter drawn often.
ANY_TEXT = st.text(
    st.sampled_from("\n\r\x1b\\\u2028\udc80\udcff\ud800\u00e9")
    | st.integers(0, sys.maxunicode).map(chr)
)


def _stream(encoding: str) -> io.TextIOWrapper:
    """Open a strict stream in memory.

    Returns
    -------
    io.TextIOWrapper
        A stream that refuses what ``encoding`` cannot hold.
    """
    return io.TextIOWrapper(io.BytesIO(), encoding=encoding, errors="strict")


@given(text=ANY_TEXT, encoding=ENCODINGS)
@example(text="a\nb\udcff\u00e9", encoding="ascii")
def test_any_text_becomes_one_writable_line(text: str, encoding: str) -> None:
    """The stream accepts the result, which holds nothing unprintable."""
    stream = _stream(encoding)

    result = shown(text, stream)

    assert result.isprintable(), ascii(result)
    stream.write(result)
    stream.flush()


@given(text=ANY_TEXT, encoding=ENCODINGS)
def test_only_what_cannot_be_written_is_changed(text: str, encoding: str) -> None:
    """Each character stays, backslashes too, or becomes its own escape."""
    stream = _stream(encoding)
    highest = {"ascii": 0x7F, "latin-1": 0xFF, "utf-8": sys.maxunicode}[encoding]

    pieces = [(character, shown(character, stream)) for character in text]

    assert shown(text, stream) == "".join(piece for _, piece in pieces), ascii(text)
    for character, piece in pieces:
        if character.isprintable() and ord(character) <= highest:
            assert piece == character, ascii(character)
        else:
            assert piece.startswith("\\"), ascii(character)
            assert len(piece) > 1, ascii(character)
