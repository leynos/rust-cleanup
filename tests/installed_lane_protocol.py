"""Challenge actual installed results through the existing terminal validator.

This qualification-only control is separate from lifecycle orchestration. For
example, missing_terminal(actual_xml) must refuse a copied successful case set
after one real terminal is removed; it never synthesizes a Cargo result.
"""

import typing as typ
from xml.etree.ElementTree import Element, tostring  # ruff: ignore[suspicious-xml-etree-import] - construct/serialize only

import installed_lane_results as results
from defusedxml import ElementTree
from installed_wheel import require


def missing_terminal(data: bytes) -> dict:
    """Refuse a copy of actual results with one successful case omitted.

    Returns
    -------
    dict
        The named refusal and identity removed from the actual input.

    Raises
    ------
    ValueError
        If the dropped-result defect is accepted.
    """
    root = ElementTree.fromstring(data)
    parent = next(node for node in root.iter() if node.find("testcase") is not None)
    removed = typ.cast("Element", parent.find("testcase"))
    require(removed is not None, "missing result control input")
    parent.remove(removed)
    try:
        results.terminals(tostring(root), 0)
    except ValueError as error:
        require(
            "missing terminal case" in str(error), "unrelated dropped-result refusal"
        )
        return {
            "control": "missing-actual-terminal",
            "refusal": str(error),
            "removed_name": removed.get("name"),
        }
    message = "missing actual terminal was accepted"
    raise ValueError(message)
