import json
from pathlib import Path
import tempfile
import unittest

import requests

from otdem.catalog import DATASETS, get_dataset
from otdem.client import (Cancelled, DownloadError, download, fetch, normalize_coverage,
                          notices, request_parameters, validate_bounds)


POLYGON = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class Response:
    def __init__(self, chunks=(b"II*\x00raster",), status=200, headers=None):
        self.chunks = chunks
        self.status_code = status
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_content(self, chunk_size):
        for chunk in self.chunks:
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk


class Session:
    def __init__(self, response=None, error=None):
        self.response = response or Response()
        self.error = error
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise self.error
        return self.response


class CatalogTests(unittest.TestCase):
    def test_all_products_unique(self):
        self.assertEqual(len(DATASETS), 18)
        self.assertEqual(len({d.code for d in DATASETS}), 18)
        self.assertEqual(len({d.footprint_id for d in DATASETS}), 18)

    def test_all_routes(self):
        for dataset in DATASETS:
            params = request_parameters(dataset, (-112, 33, -111, 34), "test-secret")
            self.assertEqual(params[dataset.parameter], dataset.code)
            self.assertEqual(params["outputFormat"], "GTiff")
            self.assertEqual(dataset.endpoint, "usgsdem" if dataset.code.startswith("USGS") else "globaldem")
            self.assertEqual(dataset.parameter, "datasetName" if dataset.code.startswith("USGS") else "demtype")

    def test_invalid_dataset(self):
        with self.assertRaises(ValueError):
            get_dataset("not-a-product")

    def test_bounds(self):
        for bounds in [(0, 0, 0, 1), (170, 0, -170, 1), (-181, 0, 0, 1),
                       (0, 0, float("inf"), 1), (0, -91, 1, 1), (0, 0, 1, float("nan"))]:
            with self.subTest(bounds=bounds), self.assertRaises(DownloadError):
                validate_bounds(bounds)

    def test_anadem(self):
        with self.assertRaises(DownloadError):
            notices(get_dataset("ANADEM"), (-112, 33, -111, 34))
        self.assertTrue(notices(get_dataset("ANADEM"), (-83, -10, -70, 0)))
        self.assertEqual(notices(get_dataset("ANADEM"), (-70, -10, -60, 0)), [])


class NetworkTests(unittest.TestCase):
    def test_fixed_errors_and_single_attempt(self):
        for status in [301, 400, 401, 403, 404, 413, 422, 429, 500]:
            session = Session(Response(chunks=(b"SECRET=https://private",), status=status))
            with self.subTest(status=status), self.assertRaises(DownloadError) as context:
                fetch("https://example.test", session=session)
            self.assertNotIn("SECRET", str(context.exception))
            self.assertNotIn("https://", str(context.exception))
            self.assertEqual(len(session.calls), 1)

    def test_timeout_and_connection_redacted(self):
        for error in [requests.Timeout("https://host?API_Key=SECRET"), requests.ConnectionError("SECRET")]:
            with self.assertRaises(DownloadError) as context:
                fetch("https://example.test", session=Session(error=error))
            self.assertNotIn("SECRET", str(context.exception))

    def test_network_configuration(self):
        session = Session()
        fetch("https://example.test", session=session)
        self.assertEqual(session.calls[0][1]["timeout"], (30, 300))
        self.assertFalse(session.calls[0][1]["allow_redirects"])

    def test_response_size_limit(self):
        with self.assertRaises(DownloadError):
            fetch("https://example.test", max_bytes=2, session=Session())

    def test_empty_response(self):
        with self.assertRaises(DownloadError):
            fetch("https://example.test", session=Session(Response(chunks=())))

    def test_cancel_before_request(self):
        session = Session()
        with self.assertRaises(Cancelled):
            fetch("https://example.test", cancelled=lambda: True, session=session)
        self.assertEqual(session.calls, [])


class OutputTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.output = Path(self.directory.name) / "dem.tif"

    def run_download(self, **kwargs):
        defaults = dict(validate_raster=lambda p: Path(p).read_bytes().startswith(b"II*"), session=Session())
        defaults.update(kwargs)
        return download(get_dataset("COP30"), (-112, 33, -111, 34), "SECRET", str(self.output), **defaults)

    def assert_no_partials(self):
        self.assertEqual(list(Path(self.directory.name).glob(".otdem-*")), [])

    def test_success(self):
        progress = []
        self.assertEqual(self.run_download(progress=progress.append), str(self.output))
        self.assertTrue(self.output.read_bytes().startswith(b"II*"))
        self.assertEqual(progress[-1], 100)
        self.assert_no_partials()

    def test_no_overwrite(self):
        self.output.write_bytes(b"original")
        with self.assertRaises(DownloadError):
            self.run_download()
        self.assertEqual(self.output.read_bytes(), b"original")

    def test_overwrite_success(self):
        self.output.write_bytes(b"original")
        self.run_download(overwrite=True)
        self.assertTrue(self.output.read_bytes().startswith(b"II*"))

    def test_invalid_raster_preserves_original(self):
        self.output.write_bytes(b"original")
        with self.assertRaises(DownloadError):
            self.run_download(overwrite=True, session=Session(Response(chunks=(b"<html>SECRET</html>",))))
        self.assertEqual(self.output.read_bytes(), b"original")
        self.assert_no_partials()

    def test_interrupted_transfer(self):
        self.output.write_bytes(b"original")
        with self.assertRaises(DownloadError):
            self.run_download(overwrite=True, session=Session(Response(chunks=(b"II*", requests.ConnectionError("SECRET")))))
        self.assertEqual(self.output.read_bytes(), b"original")
        self.assert_no_partials()

    def test_cancel_after_validation(self):
        cancelled = [False]
        def validate(path):
            cancelled[0] = True
            return True
        with self.assertRaises(Cancelled):
            self.run_download(validate_raster=validate, cancelled=lambda: cancelled[0])
        self.assertFalse(self.output.exists())
        self.assert_no_partials()

    def test_output_extension(self):
        self.output = self.output.with_suffix(".img")
        with self.assertRaises(DownloadError):
            self.run_download()


class CoverageTests(unittest.TestCase):
    def test_raster_edge_excess_is_clipped_not_wrapped(self):
        polygon = {"type": "Polygon", "coordinates": [[[-180.00125, 0], [-179.9, 0], [-179.9, 1], [-180.00125, 0]]]}
        result = normalize_coverage(json.dumps(polygon))
        ring = result["features"][0]["geometry"]["coordinates"][0]
        self.assertEqual(ring[0][0], -180)
        self.assertEqual(ring[0], ring[-1])
        polygon["coordinates"][0][0][0] = -181
        with self.assertRaises(DownloadError):
            normalize_coverage(json.dumps(polygon))

    def test_supported_wrappers(self):
        multi = {"type": "MultiPolygon", "coordinates": [POLYGON["coordinates"]]}
        feature = {"type": "Feature", "properties": {}, "geometry": POLYGON}
        for document in [POLYGON, multi, feature, {"type": "FeatureCollection", "features": [feature]}]:
            self.assertEqual(len(normalize_coverage(json.dumps(document))["features"]), 1)

    def test_invalid_and_empty(self):
        for document in [None, [], {}, {"type": "Point", "coordinates": [0, 0]},
                         {"type": "FeatureCollection", "features": []},
                         {"type": "Polygon", "coordinates": []},
                         {"type": "Polygon", "coordinates": [[[0, 0], [1, 1]]]}]:
            with self.subTest(document=document), self.assertRaises(DownloadError):
                normalize_coverage(json.dumps(document))


if __name__ == "__main__":
    unittest.main()
