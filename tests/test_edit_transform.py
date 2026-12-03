import unittest
from xml.etree import ElementTree as ET

from backend.svg_edit import edit
from backend.svg_edit.component_edit import EditSession


class TransformTests(unittest.TestCase):
    scene = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 384 384"><g id="boat"><rect id="sail" x="16" y="48" width="32" height="64"/></g></svg>'

    def test_explicit_parent_local_pivot_replays_under_transformed_parent(self):
        scene = self.scene.replace('id="boat"', 'id="boat" transform="scale(2)"')
        inputs = [
            ("Rotate sail by 33.25 deg at (32, 80)", "rotate(33.25 32 80)"),
            ("Skew sail x by -15 deg at (16, 48)", "translate(16 48) skewX(-15) translate(-16 -48)"),
            ("Skew sail y by 12 deg at (-2.5, 8)", "translate(-2.5 8) skewY(12) translate(2.5 -8)"),
        ]
        session = EditSession(scene)
        accumulated = []
        for command, expected in inputs:
            preview, _ = session.run([command], commit=False)
            committed, _ = session.run([command])
            accumulated.insert(0, expected)
            self.assertEqual(preview, committed)
            root = ET.fromstring(committed)
            self.assertEqual(root.find(".//*[@id='sail']").get("transform"), " ".join(accumulated))
            self.assertEqual(root.find(".//*[@id='boat']").get("transform"), "scale(2)")

    def test_default_pivot_and_invalid_angles(self):
        for axis in ("x", "y"):
            result = edit(self.scene, f"Skew sail {axis} by 10 deg")
            transform = ET.fromstring(result["svg"]).find(".//*[@id='sail']").get("transform")
            self.assertEqual(transform, f"translate(32 80) skew{axis.upper()}(10) translate(-32 -80)")
        for command in ("Skew sail y by -90 deg", "Skew sail x by 90 deg at (0, 1)",
                        "Rotate sail by 400 deg at (1, 2)", "Skew sail x by 8 deg at (99999999999, 10)"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                edit(self.scene, command)
