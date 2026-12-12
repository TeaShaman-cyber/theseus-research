import io
import unittest
from unittest.mock import patch

from scipy.io import netcdf_file

from wgm_range import fetch, header


class RangeTests(unittest.TestCase):
    def test_classic_grid_header(self):
        buffer = io.BytesIO()
        with netcdf_file(buffer, "w") as f:
            f.createDimension("x", 3)
            f.createDimension("y", 2)
            f.node_offset = 0
            f.createVariable("x", "f", ("x",))[:] = [0, 1, 2]
            f.createVariable("y", "f", ("y",))[:] = [0, 1]
            f.createVariable("z", "f", ("y", "x"))[:] = [[1, 2, 3], [4, 5, 6]]
            f.flush()
            payload = buffer.getvalue()
        dims, variables = header(payload)
        self.assertEqual(dims, [("x", 3), ("y", 2)])
        self.assertEqual(variables["z"][0], [1, 0])
        self.assertEqual(variables["z"][3], 24)

    def test_wrong_magic_rejected(self):
        with self.assertRaises(ValueError):
            header(b"CDF\x02")

    def test_oversized_request_rejected_before_io(self):
        with patch("wgm_range.urlopen") as mock:
            with self.assertRaises(ValueError):
                fetch("https://example.invalid", 0, 16_000_000)
            mock.assert_not_called()

    def test_range_response_validation(self):
        with patch("wgm_range.urlopen") as mock:
            response = mock.return_value.__enter__.return_value
            response.status = 206
            response.headers = {"Content-Range": "bytes 5-7/20", "ETag": '"abc"'}
            response.read.return_value = b"abc"
            self.assertEqual(
                fetch("https://example.invalid", 5, 7, '"abc"'), (b"abc", '"abc"', 20)
            )
            for status, headers in (
                (200, response.headers),
                (206, {"Content-Range": "bytes 6-8/20", "ETag": '"abc"'}),
                (206, {"Content-Range": "bytes 5-7/20", "ETag": '"changed"'}),
            ):
                response.status, response.headers = status, headers
                with self.assertRaises(RuntimeError):
                    fetch("https://example.invalid", 5, 7, '"abc"')


if __name__ == "__main__":
    unittest.main()
