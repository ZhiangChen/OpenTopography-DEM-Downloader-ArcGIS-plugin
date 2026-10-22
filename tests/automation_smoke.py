"""Licensed ArcGIS tests for batch tools and execution of generated Python."""
import csv
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import arcpy
import numpy as np
from otdem import automation, client


def rows(path):
    with Path(path).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    arcpy.ImportToolbox(str(ROOT / "OpenTopography.pyt"))
    extent = arcpy.Extent(-111.96, 33.42, -111.95, 33.43, spatial_reference=arcpy.SpatialReference(4269))
    chosen = arcpy.ListTransformations(extent.spatialReference, arcpy.SpatialReference(4326), extent)[1]
    with tempfile.TemporaryDirectory(prefix="otdem-automation-", ignore_cleanup_errors=True) as temporary:
        folder = Path(temporary) / "O'Brien DEM exports"
        folder.mkdir()
        assert automation.folder_error(str(folder)) is None
        assert automation.folder_error('"' + str(folder) + '"') is None
        assert "does not exist" in automation.folder_error(folder / "missing")
        assert "filename" in automation.script_error(folder)
        fixture = folder / "fixture.tif"
        raster = arcpy.NumPyArrayToRaster(np.ones((4, 4), dtype="float32"))
        raster.save(str(fixture))
        del raster
        raster_bytes = fixture.read_bytes()

        def fetch(url, **kwargs):
            kwargs["sink"].write(raster_bytes)

        with patch("otdem.credentials.read_key", return_value="test-secret"), patch("otdem.client.fetch", side_effect=fetch):
            first = arcpy.otdem.BatchDownloadDEM(["COP30", "COP90"], extent, str(folder), True)
            first_rows = rows(first[0])
            assert [r["status"] for r in first_rows] == ["success", "success"]
            second = arcpy.otdem.BatchDownloadDEM(["COP30", "COP90"], extent, str(folder), True)
            assert set(r["output"] for r in first_rows).isdisjoint(r["output"] for r in rows(second[0]))
            assert all(Path(r["output"]).read_bytes() == raster_bytes for r in first_rows)

        # Export needs neither a saved key nor a network request.
        script = folder / "download script.py"
        with patch("otdem.credentials.read_key", side_effect=AssertionError("Export read a key")), \
                patch("otdem.client.fetch", side_effect=AssertionError("Export used network")), \
                arcpy.EnvManager(geographicTransformations=chosen, overwriteOutput=True):
            arcpy.otdem.ExportDownloadScript(["COP30", "COP90"], extent, str(folder), True, str(script))
        source = script.read_text(encoding="utf-8")
        assert "test-secret" not in source
        compile(source, str(script), "exec")
        try:
            automation.export_script(script, [], ROOT / "OpenTopography.pyt", "", False, True)
        except client.DownloadError:
            pass
        else:
            raise AssertionError("Existing script was replaced")
        assert script.read_text(encoding="utf-8") == source
        # Existing files accepted by Pro's overwrite setting must also be
        # accepted by the exporter, including quoted Windows copy-as-path input.
        with arcpy.EnvManager(geographicTransformations=chosen, overwriteOutput=True), \
                patch("otdem.credentials.read_key", side_effect=AssertionError("Export read a key")):
            replaced = arcpy.otdem.ExportDownloadScript(
                ["COP30", "COP90"], extent, '"' + str(folder) + '"', True, '"' + str(script) + '"')
            assert Path(replaced[0]) == script
        assert automation.script_error(script, overwrite=True) is None
        assert "Overwrite Outputs" in automation.script_error(script, overwrite=False)
        source = script.read_text(encoding="utf-8")
        # New licensed Python process: no pre-imported toolbox or inherited env.
        harness = f'''
import runpy
from pathlib import Path
from unittest.mock import patch
import arcpy
def fetch(url, **kwargs):
    assert arcpy.env.geographicTransformations == {chosen!r}
    kwargs["sink"].write(Path({str(fixture)!r}).read_bytes())
with patch("otdem.credentials.read_key", return_value="test-secret"), patch("otdem.client.fetch", side_effect=fetch):
    runpy.run_path({str(script)!r}, run_name="__main__")
'''
        result = subprocess.run([sys.executable, "-c", harness], cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr

        # Pasting generated source into a notebook has __name__ but no __file__.
        for failure in (False, True):
            reports_before = set(folder.glob("batch_report_*.csv"))
            namespace = {"__name__": "__main__"}
            effect = client.DownloadError("Service unavailable; retry later.") if failure else fetch
            with patch("otdem.credentials.read_key", return_value="test-secret"), \
                    patch("otdem.client.fetch", side_effect=effect), \
                    patch("sys.exit", side_effect=AssertionError("Notebook called sys.exit")):
                exec(compile(source, "<notebook-cell>", "exec"), namespace)
            assert namespace["status"] == int(failure)
            assert "__file__" not in namespace
            reports = set(folder.glob("batch_report_*.csv")) - reports_before
            assert len(reports) == 1
            assert all(r["status"] == ("failed" if failure else "success") for r in rows(reports.pop()))

        failed_folder = folder / "failed-tool"
        failed_folder.mkdir()
        with patch("otdem.credentials.read_key", return_value="test-secret"), \
                patch("otdem.client.fetch", side_effect=client.DownloadError("Service unavailable; retry later.")):
            try:
                arcpy.otdem.BatchDownloadDEM(["COP30", "COP90"], extent, str(failed_folder), False)
            except arcpy.ExecuteError:
                pass
            else:
                raise AssertionError("Failed batch reported success")
        failed_report = next(failed_folder.glob("batch_report_*.csv"))
        assert [r["status"] for r in rows(failed_report)] == ["failed", "skipped"]

        # Partial failure, stop-on-error, existing output protection, cancellation.
        for keep_going in (True, False):
            target = folder / str(keep_going)
            target.mkdir()
            jobs = automation.make_jobs(["COP30", "COP90", "AW3D30"], extent, target)

            def fail_middle(url, **kwargs):
                if kwargs["params"].get("demtype") == "COP90":
                    raise client.DownloadError("Service unavailable; retry later.")
                fetch(url, **kwargs)

            with patch("otdem.credentials.read_key", return_value="test-secret"), \
                    patch("otdem.client.fetch", side_effect=fail_middle):
                report = target / "report.csv"
                assert automation.run_jobs(jobs, report, keep_going) == 1
                assert [r["status"] for r in rows(report)] == ["success", "failed", "success" if keep_going else "skipped"]
            with patch("otdem.credentials.read_key", return_value="test-secret"), \
                    patch("otdem.client.fetch") as network, arcpy.EnvManager(overwriteOutput=False):
                assert automation.run_jobs(jobs[:1], target / "exists.csv") == 1
                network.assert_not_called()
            with patch("otdem.credentials.read_key", return_value="test-secret"), \
                    patch("otdem.arcgis.download_dem", side_effect=client.Cancelled("Operation cancelled.")):
                try:
                    automation.run_jobs(jobs, target / "cancelled.csv")
                except client.Cancelled:
                    pass
                else:
                    raise AssertionError("Cancellation swallowed")
                assert rows(target / "cancelled.csv")[0]["status"] == "cancelled"
        assert all("test-secret" not in p.read_text(encoding="utf-8") for p in folder.rglob("*.csv"))
    print("Automation smoke checks passed (offline, including generated script in a fresh process).")


if __name__ == "__main__":
    main()
