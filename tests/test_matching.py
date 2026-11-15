import unittest

from matching import matched_need_terms, region_is_supported


class MatchingSmokeCheck(unittest.TestCase):
    def test_matches_phrases_without_partial_word_matches(self):
        self.assertEqual(
            matched_need_terms("I need help with college fees and tuition", ["college fees", "fee", "tuition"]),
            ["college fees", "tuition"],
        )

    def test_region_filter_matches_production_rules(self):
        self.assertTrue(region_is_supported("", []))
        self.assertTrue(region_is_supported("Telangana", ["Telangana"]))
        self.assertTrue(region_is_supported("Hyderabad, Telangana", ["Telangana"]))
        self.assertTrue(region_is_supported("", ["Telangana"]))
        self.assertFalse(region_is_supported("Andhra Pradesh", ["Telangana"]))


if __name__ == "__main__":
    unittest.main()
