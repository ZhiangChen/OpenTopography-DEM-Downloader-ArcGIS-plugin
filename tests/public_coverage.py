"""Explicit network smoke test; all 18 footprints, no API key sent."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import argparse
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from otdem.catalog import DATASETS
from otdem.client import DownloadError, fetch, normalize_coverage
from otdem.credentials import CredentialError, read_key


def check(dataset):
    try:
        payload = fetch(dataset.coverage_url, max_bytes=32 * 1024 * 1024)
        count = len(normalize_coverage(payload)["features"])
        return True, f"{dataset.code}: OK ({count} features)"
    except DownloadError as error:
        return False, f"{dataset.code}: {error}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--arcgis", action="store_true", help="Also create COP30 and GEDTM30 feature classes using licensed ArcPy.")
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check, DATASETS))
    for passed, message in results:
        print(message)
    try:
        key = read_key()
        print("Saved plugin API key available; use arcgis_smoke.py --live to test downloads.")
        key = None
    except CredentialError:
        print("Saved plugin API key unavailable; authenticated live downloads not run.")
    if args.arcgis:
        import arcpy
        from otdem.arcgis import show_coverage
        from otdem.catalog import get_dataset
        with tempfile.TemporaryDirectory(prefix="otdem-public-", ignore_cleanup_errors=True) as folder:
            gdb = arcpy.management.CreateFileGDB(folder, "coverage.gdb")[0]
            for code in ("COP30", "GEDTM30"):
                path = show_coverage(get_dataset(code), str(Path(gdb) / code))
                print(code + " live ArcGIS features: " + str(arcpy.management.GetCount(path)[0]))
            arcpy.management.ClearWorkspaceCache()
    sys.exit(0 if all(passed for passed, _ in results) else 1)
