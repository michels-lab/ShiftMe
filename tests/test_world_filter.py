import unittest

from shiftme.world_filter import filter_worlds, selection_index


class WorldFilterTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"file": "ocean.shiftme", "name": "Océano Nocturno"},
            {"file": "forest.shiftme", "name": "Bosque de Cristal"},
            {"file": "city.shiftme", "name": "Ciudad Nocturna"},
        ]

    def test_search_is_accent_case_and_word_order_insensitive(self):
        self.assertEqual(filter_worlds(self.rows, "NOCTURNO oceano"), [self.rows[0]])
        self.assertEqual(filter_worlds(self.rows, "cristal bosque"), [self.rows[1]])

    def test_original_order_and_optional_alphabetical_order(self):
        self.assertEqual(filter_worlds(self.rows, " "), self.rows)
        self.assertEqual(filter_worlds(self.rows, "", True),
                         [self.rows[1], self.rows[2], self.rows[0]])
        self.assertEqual(self.rows[0]["file"], "ocean.shiftme")

    def test_selection_survives_sort_and_matching_filter(self):
        selected = self.rows[0]["file"]
        self.assertEqual(selection_index(filter_worlds(self.rows, "", True), selected), 2)
        self.assertEqual(selection_index(filter_worlds(self.rows, "nocturno"), selected), 0)
        self.assertEqual(selection_index(filter_worlds(self.rows, "bosque"), selected), 0)
        self.assertIsNone(selection_index([], selected))


if __name__ == "__main__":
    unittest.main()
