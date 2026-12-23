import unittest

from soil_color_orgc.echorepo_view import colour_view


class ColourViewTests(unittest.TestCase):
    def test_only_allowed_fields(self):
        data = dict(status="review", lab=[33, 2, 1], munsell="5YR 3/2", carbon={},
                    scientific_status="exploratory", image_decoding={"gps": "private"})
        view = colour_view(data, "a"*64)
        self.assertEqual(view["schema"], "echorepo-colour-v1")
        self.assertEqual(view["lab"], data["lab"])
        self.assertEqual(view["status"], "review")
        self.assertNotIn("carbon", view)
        self.assertNotIn("image_decoding", view)

    def test_no_match(self):
        data = dict(status="insufficient_soil_pixels", scientific_status="exploratory")
        view = colour_view(data, "b"*64)
        self.assertIsNone(view["munsell"])
        self.assertIsNone(view["lab"])
