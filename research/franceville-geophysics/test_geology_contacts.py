import unittest

import numpy as np

from geology_contacts import band_summary, contact_mask


class ContactTests(unittest.TestCase):
    def test_only_different_valid_classes_form_contacts(self):
        labels = np.array([[1, 1, 2, 0], [1, 1, 2, 0]])
        expected = np.array([[False, True, True, False]] * 2)
        np.testing.assert_array_equal(contact_mask(labels), expected)

    def test_descriptive_band_ratio(self):
        grad = np.array([[2.0, 4.0, 8.0, 10.0]])
        distances = np.array([[0.0, 10.0, 50.0, 70.0]])
        result = band_summary(grad, distances, np.ones_like(grad, dtype=bool), 15, 45)
        self.assertEqual(result["near_count"], 2)
        self.assertEqual(result["far_count"], 2)
        self.assertAlmostEqual(result["median_ratio"], 1 / 3)

    def test_empty_band_rejected(self):
        with self.assertRaises(ValueError):
            band_summary(
                np.ones((2, 2)), np.zeros((2, 2)), np.ones((2, 2), dtype=bool), 15, 45
            )
