"""Apply component instructions on the CPU to a finished model canvas."""
import math
import re
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

from .component_edit import EditSession, SVG
from .grounding import Ranker


@lru_cache(maxsize=1)
def role_head():
    return Ranker(Path(__file__).with_name("component-head-final.npz"))


def edit(source, instruction):
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", source, re.I):
        raise ValueError("Use an SVG without a DTD or external entities.")
    root = ET.fromstring(source)
    if root.tag != SVG + "svg":
        raise ValueError("Expected an SVG document.")
    if sum(1 for _ in root.iter()) > 25000:
        raise ValueError("This SVG has too many elements to edit interactively.")
    for node in root.iter():
        if node.tag in {SVG + "image", SVG + "foreignObject", SVG + "script"}:
            raise ValueError("Component editing supports vector artwork with local definitions.")
        for key, value in node.attrib.items():
            if key.rsplit("}", 1)[-1] == "href" and not value.startswith("#"):
                raise ValueError("Component references must point inside the SVG.")
    if root.get("viewBox") is None:
        try:
            width, height = (float(root.get(key, "").removesuffix("px")) for key in ("width", "height"))
        except ValueError as exc:
            raise ValueError("The SVG needs a viewBox or explicit pixel dimensions.") from exc
        root.set("viewBox", f"0 0 {width:g} {height:g}")
    try:
        box = [float(x) for x in root.get("viewBox").replace(",", " ").split()]
        valid = len(box) == 4 and all(map(math.isfinite, box)) and min(box[2:]) > 0
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("Invalid SVG viewBox.")
    result, events = EditSession(ET.tostring(root), role_head()).run([instruction])
    return {"svg": result.decode(), **events[0]}
