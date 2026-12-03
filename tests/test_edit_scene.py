import unittest
from xml.etree import ElementTree as ET

from backend.svg_edit import edit
from backend.svg_edit.component_edit import SVG


class SceneEditTests(unittest.TestCase):
    source = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<defs><linearGradient id="sky"><stop stop-color="#123456"/>'
        '<stop offset="1" stop-color="#abcdef"/></linearGradient></defs>'
        '<g id="near"><rect width="50" height="50" fill="url(#sky)"/></g>'
        '<g id="far"><rect width="20" height="20" fill="url(#sky)"/></g></svg>'
    )

    def test_swap_palette_without_changing_shared_gradient(self):
        result = edit(self.source, "Palette near #123456=#abcdef, #abcdef=#123456")
        root = ET.fromstring(result["svg"])
        near = root.find(".//*[@id='near']")[0]
        self.assertEqual(root.find(".//*[@id='far']")[0].get("fill"), "url(#sky)")
        gradient = root.find(f".//*[@id='{near.get('fill')[5:-1]}']")
        self.assertEqual([s.get("stop-color") for s in gradient], ["#abcdef", "#123456"])
        self.assertEqual(root.find(".//*[@id='sky']")[0].get("stop-color"), "#123456")

    def test_drawing_new_layer_and_transforming_siblings(self):
        result = edit(self.source, "Draw sail on near in #abcdef M0 0 L10 5 L0 9 Z")
        doc = result["svg"]
        self.assertIsNotNone(ET.fromstring(doc).find(".//*[@id='near']/" + SVG + "g[@id='sail']"))
        command = "Resize {near, far} to 80% × 80% at (25, 40)"
        updated = ET.fromstring(edit(doc, command)["svg"])
        self.assertEqual(updated.find(".//*[@id='near']").get("transform"),
                         updated.find(".//*[@id='far']").get("transform"))
        for invalid in ("Draw sail on near in #abcdef M0 0 L10 5 L0 9 Z",
                        "Draw on near in #abcdef M0 0 Z",
                        "Resize {sail, near} to 80% × 80% at (25, 40)"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                edit(doc, invalid)
