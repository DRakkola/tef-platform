"""Strict passive SVG subset for private question-bank charts."""

import re

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException


def validate_svg(content: bytes) -> None:
    try:
        text = content.decode("utf-8")
        if re.search(r"<!DOCTYPE|<!ENTITY", text, re.IGNORECASE):
            raise ValueError("SVG declarations are forbidden")
        root = ElementTree.fromstring(text, forbid_dtd=True)
        if root.tag != "{http://www.w3.org/2000/svg}svg":
            raise ValueError("Expected a namespaced SVG document")
        allowed = {
            "svg",
            "g",
            "title",
            "desc",
            "defs",
            "path",
            "rect",
            "circle",
            "ellipse",
            "line",
            "polyline",
            "polygon",
            "text",
            "tspan",
            "clipPath",
        }
        for node in root.iter():
            if node.tag not in {f"{{http://www.w3.org/2000/svg}}{tag}" for tag in allowed}:
                raise ValueError("Unsupported SVG element")
            for name, value in node.attrib.items():
                local = name.rsplit("}", 1)[-1].lower()
                if (
                    local.startswith("on")
                    or local in {"style", "href", "src"}
                    or "url(" in value.lower()
                ):
                    raise ValueError("Active or external SVG attributes are forbidden")
    except (UnicodeError, SyntaxError, DefusedXmlException) as exc:
        raise ValueError("Invalid or unsafe SVG document") from exc
