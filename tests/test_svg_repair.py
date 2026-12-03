import unittest

from backend.inference import repair_duplicate_attributes


class DuplicateAttributeRepairTests(unittest.TestCase):
    def test_preserves_first_value_and_unrelated_markup(self):
        raw = """<svg><g title='山>水' x="1" x='2'><path y='1' y="1"/></g></svg>"""
        expected = """<svg><g title='山>水' x="1"><path y='1'/></g></svg>"""
        self.assertEqual(repair_duplicate_attributes(raw), (expected, 2, 1))

    def test_clean_svg_and_comment_are_unchanged(self):
        raw = """<svg><!-- <path y='1' y='2'/> --><text>foo</text></svg>"""
        self.assertEqual(repair_duplicate_attributes(raw), (raw, 0, 0))

    def test_truncation_namespace_alias_and_additional_errors_stay_errors(self):
        for raw in (
            "<svg><path x='1' x='2'/>",
            "<svg><path x='1' x='2'></svg>",
            "<svg xmlns:p='urn:x' xmlns:q='urn:x'><path p:a='1' q:a='2'/></svg>",
            "<svg xmlns='urn:alien'><path a='1' a='2'/></svg>",
            "<svg><path x='1' x='2'/><text>&unknown;</text></svg>",
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                repair_duplicate_attributes(raw)


if __name__ == "__main__":
    unittest.main()
