"""Run with licensed Pro Python. --live additionally uses the saved OT key."""
import argparse
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import json
import importlib.machinery
import importlib.util

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import arcpy
from otdem.arcgis import project_bounds, readable_raster
from otdem.client import DownloadError


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Run a small COP30 download and public coverage fetch.")
    parser.add_argument("--usgs", choices=["USGS30m", "USGS10m", "USGS1m"], help="Also download this authorized USGS product; requires --live.")
    args = parser.parse_args()
    if args.usgs and not args.live:
        parser.error("--usgs requires --live")
    root = Path(__file__).resolve().parents[1]
    # Reproduce a long-lived Pro process retaining the old code-only catalog.
    from otdem import catalog, arcgis
    catalog.get_dataset = lambda value: catalog.BY_CODE[value]
    # The previous adapter required an output path, producing an immediate
    # TypeError when the updated toolbox omitted it in the same Pro session.
    arcgis.show_coverage = lambda dataset, output, refresh=False: output
    arcgis._SOURCE_DIGEST = None
    loader = importlib.machinery.SourceFileLoader("otdem_toolbox_smoke", str(root / "OpenTopography.pyt"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    toolbox = importlib.util.module_from_spec(spec)
    loader.exec_module(toolbox)
    import inspect
    assert inspect.signature(arcgis.show_coverage).parameters["output"].default is None
    cached_paths = arcgis._temporary_coverage_paths
    loader.exec_module(toolbox)
    assert arcgis._temporary_coverage_paths is cached_paths
    assert toolbox.get_dataset("USGS 3DEP 1/3 arc-second DEM (~10 m)").code == "USGS10m"
    assert "memory" in toolbox.output_path_error(r"memory\DownloadDEM\test.tif")
    download_tool = toolbox.DownloadDEM()
    params = download_tool.getParameterInfo()
    assert [p.name for p in params] == ["dataset", "extent", "out_raster", "out_coordinate_system"]
    assert not params[3].valueAsText
    download_tool.updateParameters(params)
    assert params[2].parameterType == "Optional"
    assert not params[2].valueAsText
    for dataset in toolbox.DATASETS:
        params[0].value = dataset.label
        download_tool.updateParameters(params)
        assert not params[2].valueAsText
    custom = Path(tempfile.gettempdir(), "custom.tif")
    params[2].value = str(custom)
    params[0].value = toolbox.get_dataset("COP30").label
    download_tool.updateParameters(params)
    assert Path(params[2].valueAsText) == custom
    params[2].value = None
    download_tool.updateParameters(params)
    assert not params[2].valueAsText
    missing_key = arcgis.credentials.CredentialError("No OpenTopography API key is saved.")
    with patch("otdem.credentials.read_key", side_effect=missing_key), patch("otdem.client.fetch") as network:
        download_tool.updateMessages(params)
        assert params[2].hasError() and "735" in params[2].message, params[2].message
        assert params[0].hasError()
        assert "Manage API Key" in params[0].message
        assert "Save / replace key" in params[0].message
        network.assert_not_called()
    with patch("otdem.credentials.read_key", return_value="test-secret"):
        download_tool.updateMessages(params)
        assert not params[0].hasError()
        assert "test-secret" not in (params[0].message or "")
    params[0].setErrorMessage("Invalid dataset selection")
    with patch("otdem.credentials.read_key", side_effect=missing_key):
        download_tool.updateMessages(params)
        assert "Invalid dataset selection" in params[0].message
    arcpy.ImportToolbox(str(root / "OpenTopography.pyt"))
    assert len(arcpy.ListTools("*_otdem")) == 5
    key_parameters = toolbox.ManageAPIKey().getParameterInfo()
    assert key_parameters == []
    assert toolbox.ManageAPIKey().label == "1. Setup - Manage API Key"
    with patch("otdem.arcgis.launch_credentials") as launch:
        arcpy.otdem.ManageAPIKey()
        launch.assert_called_once_with()
    extent = arcpy.Extent(-111.96, 33.42, -111.95, 33.43, spatial_reference=arcpy.SpatialReference(4326))
    assert project_bounds(extent) == (-111.96, 33.42, -111.95, 33.43)
    projected = extent.polygon.projectAs(arcpy.SpatialReference(3857)).extent
    bounds = project_bounds(projected)
    assert all(abs(a - b) < 1e-5 for a, b in zip(bounds, (-111.96, 33.42, -111.95, 33.43)))
    nad = arcpy.Extent(-111.96, 33.42, -111.95, 33.43, spatial_reference=arcpy.SpatialReference(4269))
    assert all(abs(a - b) < 0.001 for a, b in zip(project_bounds(nad), (-111.96, 33.42, -111.95, 33.43)))
    transformations = arcpy.ListTransformations(nad.spatialReference, arcpy.SpatialReference(4326), nad)
    assert len(transformations) > 1
    chosen = transformations[1]
    expected = project_bounds(nad, chosen)
    with arcpy.EnvManager(geographicTransformations=chosen):
        assert project_bounds(nad) == expected
        assert project_bounds(extent) == (extent.XMin, extent.YMin, extent.XMax, extent.YMax)
    with arcpy.EnvManager(geographicTransformations="~" + chosen.lstrip("~")):
        assert project_bounds(nad) == expected
    chain = transformations[-1]
    with arcpy.EnvManager(geographicTransformations="'" + chain + "'"):
        assert project_bounds(nad) == project_bounds(nad, chain)
    with arcpy.EnvManager(geographicTransformations="Arc_1950_To_WGS_1984_1;" + chosen):
        assert project_bounds(nad) == expected
    with arcpy.EnvManager(geographicTransformations="Arc_1950_To_WGS_1984_1"), patch("arcpy.AddWarning") as warning:
        assert project_bounds(nad) == project_bounds(nad, transformations[0])
        warning.assert_called_once()
    for invalid in [arcpy.Extent(0, 0, 1, 1),
                    arcpy.Extent(170, 0, 190, 1, spatial_reference=arcpy.SpatialReference(4326)),
                    arcpy.Extent(18924313, 0, 21150703, 111325, spatial_reference=arcpy.SpatialReference(3857))]:
        try:
            project_bounds(invalid)
        except DownloadError:
            pass
        else:
            raise AssertionError("Invalid extent was accepted")
    with tempfile.TemporaryDirectory(prefix="otdem-smoke-", ignore_cleanup_errors=True) as folder, patch("tempfile.tempdir", folder):
        # A folder can be deleted/recreated without changing the parameter text.
        # Pro may recreate the validator while retaining its parameter messages.
        restored_folder = Path(folder) / "restored"
        restored_folder.mkdir()
        export_params = toolbox.ExportDownloadScript().getParameterInfo()
        export_params[2].value = str(restored_folder)
        export_params[4].value = str(restored_folder / "download.py")
        toolbox.ExportDownloadScript().updateMessages(export_params)
        assert not export_params[2].hasError()
        restored_folder.rmdir()
        toolbox.ExportDownloadScript().updateMessages(export_params)
        assert export_params[2].hasWarning() and export_params[4].hasWarning()
        assert not export_params[2].hasError() and not export_params[4].hasError()
        export_params[1].value = extent
        try:
            toolbox.ExportDownloadScript().execute(export_params, None)
        except arcpy.ExecuteError:
            pass
        else:
            raise AssertionError("Advisory path warning allowed an invalid export")
        restored_folder.mkdir()
        # Simulate Pro clicking Run without invoking either validator again.
        toolbox.ExportDownloadScript().execute(export_params, None)
        assert (restored_folder / "download.py").is_file()
        (restored_folder / "download.py").unlink()
        toolbox.ExportDownloadScript().updateParameters(export_params)
        assert not export_params[2].hasError() and not export_params[4].hasError()
        assert export_params[2].valueAsText == str(restored_folder)
        assert export_params[4].valueAsText == str(restored_folder / "download.py")
        toolbox.ExportDownloadScript().updateMessages(export_params)
        assert not export_params[2].hasError() and not export_params[4].hasError()
        script_file = restored_folder / "download.py"
        script_file.write_text("# existing script", encoding="utf-8")
        with arcpy.EnvManager(overwriteOutput=False):
            toolbox.ExportDownloadScript().updateMessages(export_params)
            assert export_params[4].hasWarning() and not export_params[4].hasError()
            script_file.unlink()
            toolbox.ExportDownloadScript().updateParameters(export_params)
            assert not export_params[4].hasError()
            toolbox.ExportDownloadScript().updateMessages(export_params)
            assert not export_params[4].hasError()
        # Retry the actual GP tool in the same process after a failed run.
        restored_folder.rmdir()
        try:
            arcpy.otdem.ExportDownloadScript(["COP30"], extent, str(restored_folder), True, str(script_file))
        except arcpy.ExecuteError:
            pass
        else:
            raise AssertionError("Missing folder was accepted")
        restored_folder.mkdir()
        exported = arcpy.otdem.ExportDownloadScript(["COP30"], extent, str(restored_folder), True, str(script_file))
        assert Path(exported[0]).is_file()
        import numpy as np
        fixture = str(Path(folder) / "fixture.tif")
        raster = arcpy.NumPyArrayToRaster(np.ones((10, 10), dtype="float32"),
                                          arcpy.Point(-111.96, 33.42), 0.001, 0.001)
        with arcpy.EnvManager(outputCoordinateSystem=arcpy.SpatialReference(4326)):
            raster.save(fixture)
        del raster
        arcpy.management.DefineProjection(fixture, arcpy.SpatialReference(4326))
        assert readable_raster(fixture)
        raster_bytes = Path(fixture).read_bytes()
        geometry = {"type": "Polygon", "coordinates": [[[-112, 33], [-111, 33], [-111, 34], [-112, 33]]]}

        def offline_fetch(url, **kwargs):
            if kwargs.get("sink") is not None:
                kwargs["sink"].write(raster_bytes)
                return b""
            return json.dumps(geometry).encode()

        coverage_tool = toolbox.ShowDatasetCoverage()
        coverage_params = coverage_tool.getParameterInfo()
        assert [p.name for p in coverage_params] == ["dataset", "refresh", "out_coverage"]
        assert coverage_params[2].direction == "Output"
        assert coverage_params[2].parameterType == "Derived"
        with patch("otdem.credentials.read_key", return_value="test-key"), patch("otdem.client.fetch", side_effect=offline_fetch):
            # Exercise environment propagation through the actual toolbox entry point.
            with arcpy.EnvManager(geographicTransformations=chosen):
                transformed = arcpy.otdem.DownloadDEM("COP30", nad, str(Path(folder) / "transformed.tif"))
                assert "Geographic transformation: " + chosen in transformed.getMessages()
            result = arcpy.otdem.DownloadDEM("COP30", extent, str(Path(folder) / "mock_download.tif"))
            assert readable_raster(result[0])
            assert "test-key" not in result.getMessages()
            assert Path(result[0]).read_bytes() == raster_bytes
            for wkid in (4326, 3857, 32612, 26912):
                out = str(Path(folder) / f"crs_{wkid}.tif")
                projected = arcpy.otdem.DownloadDEM("COP30", extent, out, arcpy.SpatialReference(wkid))
                assert readable_raster(projected[0])
                assert arcpy.Describe(out).spatialReference.factoryCode == wkid
                if wkid == 4326:
                    assert Path(out).read_bytes() == raster_bytes
            temporary_outputs = []
            for memory_path in (r"memory\DownloadDEM\test.tif", r"in_memory\test"):
                result = arcpy.otdem.DownloadDEM("COP30", extent, memory_path)
                assert readable_raster(result[0])
                assert Path(result[0]).is_relative_to(Path(folder))
                assert "temporary GeoTIFF" in result.getMessages()
                temporary_outputs.append(result[0])
            assert temporary_outputs[0] != temporary_outputs[1]
            previous_temp = temporary_outputs[0]
            previous_bytes = Path(previous_temp).read_bytes()
            with arcpy.EnvManager(overwriteOutput=False):
                rerun = arcpy.otdem.DownloadDEM("COP30", extent, previous_temp)
                assert rerun[0] != previous_temp
                assert readable_raster(rerun[0])
                assert "000725" not in rerun.getMessages()
            assert Path(previous_temp).read_bytes() == previous_bytes
            # Explicit normal disk paths must retain normal overwrite behavior.
            normal = toolbox.DownloadDEM().getParameterInfo()[2]
            normal.value = str(Path(folder) / "mock_download.tif")
            toolbox.normalize_memory_output(normal)
            assert normal.valueAsText == str(Path(folder) / "mock_download.tif")
            result = arcpy.otdem.DownloadDEM("USGS 3DEP 1/3 arc-second DEM (~10 m)", extent,
                                            str(Path(folder) / "mock_usgs10.tif"))
            assert readable_raster(result[0])
            output = arcpy.otdem.ShowDatasetCoverage("COP30")[0]
            assert Path(output).is_relative_to(Path(folder))
            assert int(arcpy.management.GetCount(output)[0]) > 0
            with arcpy.EnvManager(overwriteOutput=False):
                assert arcpy.otdem.ShowDatasetCoverage("COP30", False)[0] == output
                refreshed = arcpy.otdem.ShowDatasetCoverage("Copernicus Global DSM 30m", True)[0]
                assert refreshed != output
                assert int(arcpy.management.GetCount(refreshed)[0]) > 0
                assert arcpy.otdem.ShowDatasetCoverage("COP30")[0] == refreshed
            different = arcpy.otdem.ShowDatasetCoverage("USGS10m")[0]
            assert different != refreshed
            assert "USGS10m" in different
        if args.live:
            for code in ["COP30"] + ([args.usgs] if args.usgs else []):
                output = str(Path(folder) / (code + ".tif"))
                arcpy.otdem.DownloadDEM(code, extent, output)
                assert readable_raster(output)
            output = arcpy.otdem.ShowDatasetCoverage("COP30", True)[0]
            assert int(arcpy.management.GetCount(output)[0]) > 0
            # Reusing matching output must work without overwrite.
            with arcpy.EnvManager(overwriteOutput=False):
                assert arcpy.otdem.ShowDatasetCoverage("COP30", False)[0] == output
        arcpy.management.ClearWorkspaceCache()
    print("ArcGIS smoke checks passed" + (" (including live requests)." if args.live else " (offline)."))


if __name__ == "__main__":
    main()
