import unittest
from xml.etree import ElementTree as ET

from backend.svg_edit import edit
from backend.svg_edit.component_edit import SVG


class TargetColorTests(unittest.TestCase):
    def test_shared_neutral_gradient_is_private_to_target(self):
        source = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 1"><defs><linearGradient id="paper"><stop stop-color="#fff"/><stop offset="1" stop-color="#ccc"/></linearGradient></defs><g id="background" fill="url(#paper)"><rect width="2" height="1"/></g><rect id="camera" width="1" height="1" fill="url(#paper)"/></svg>'
        for command in ("Recolor background to blue", "把背景改成蓝色"):
            root = ET.fromstring(edit(source, command)["svg"])
            self.assertEqual(root.find(".//*[@id='camera']").get("fill"), "url(#paper)")
            self.assertEqual(root.find(".//*[@id='paper']")[0].get("stop-color"), "#fff")
            paint = root.find(".//*[@id='background']").get("fill")
            gradient = root.find(f".//*[@id='{paint[5:-1]}']")
            self.assertEqual([s.get("stop-color") for s in gradient], ["#0000ff", "#0000cc"])

    def test_exact_id_and_arbitrary_color_on_implicit_fill(self):
        source = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 1"><rect id="tile" width="2" height="1"/></svg>'
        for color, expected in (("rebeccapurple", "#663399"), ("#37b9aa", "#37b9aa"), ("#1234", "#11223344")):
            root = ET.fromstring(edit(source, f"Recolor tile to {color}")["svg"])
            self.assertEqual(root.find(SVG + "rect").get("fill"), expected)
