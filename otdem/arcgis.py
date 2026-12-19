"""ArcPy adapter. Import only inside ArcGIS Pro's licensed Python runtime."""
from contextlib import contextmanager
from hashlib import sha256
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

import arcpy

from . import client, credentials


def current_project():
    try:
        return arcpy.mp.ArcGISProject("CURRENT")
    except (OSError, RuntimeError):
        return None


def project_bounds(value, transformation=None):
    """Densify all four edges before projection; detect longitude discontinuities."""
    try:
        sr = value.spatialReference
        if sr is None or sr.name in (None, "", "Unknown"):
            raise client.DownloadError("The extent needs a known coordinate system. Set its CRS in the extent control.")
        west, south, east, north = value.XMin, value.YMin, value.XMax, value.YMax
        if not all(math.isfinite(v) for v in (west, south, east, north)) or west >= east or south >= north:
            raise client.DownloadError("The extent must be non-empty and finite. Split antimeridian-crossing extents.")
        extent = arcpy.Extent(west, south, east, north, spatial_reference=sr)
        target = arcpy.SpatialReference(4326)
        transforms = arcpy.ListTransformations(sr, target, extent)
        if transformation and transformation not in transforms:
            raise client.DownloadError("The geographic transformation is not applicable to this extent and WGS84.")
        selected = transformation
        if not selected and sr.GCS.name != target.GCS.name:
            # Environment entries are alternatives, not a transformation chain.
            # ArcGIS accepts transformations in either direction; use the name
            # returned for this source/target pair when matching reverse entries.
            configured = [item.strip().strip("'") for item in
                          (arcpy.env.geographicTransformations or "").split(";") if item.strip()]
            for item in configured:
                selected = next((name for name in transforms
                                 if name == item or name.lstrip("~") == item.lstrip("~")), None)
                if selected:
                    break
            if configured and not selected:
                arcpy.AddWarning("No Geographic Transformations environment entry applies to this extent and WGS84. "
                                 "Using automatic selection. To override, use Environments > Geographic Transformations.")
        selected = selected or (transforms[0] if transforms else None)
        if not selected and sr.GCS.name != target.GCS.name:
            raise client.DownloadError("No applicable datum transformation is installed. Install the required ArcGIS coordinate-system data.")
        if selected:
            arcpy.AddMessage("Geographic transformation: " + selected)
        if sr.factoryCode == 4326:
            return client.validate_bounds((west, south, east, north))
        # Points are projected individually to retain edge order across the dateline.
        corners = [(west, south), (east, south), (east, north), (west, north), (west, south)]
        coordinates = []
        for start, end in zip(corners, corners[1:]):
            for index in range(257):
                client.check_cancel(lambda: arcpy.env.isCancelled)
                fraction = index / 256
                point = arcpy.Point(start[0] + fraction * (end[0] - start[0]),
                                    start[1] + fraction * (end[1] - start[1]))
                projected = arcpy.PointGeometry(point, sr).projectAs(target, selected).firstPoint
                if projected is None or not math.isfinite(projected.X) or not math.isfinite(projected.Y):
                    raise client.DownloadError("The extent cannot be projected to WGS84. Choose a smaller valid area.")
                coordinates.append((projected.X, projected.Y))
        if any(abs(a[0] - b[0]) > 180 for a, b in zip(coordinates, coordinates[1:])):
            raise client.DownloadError("The extent crosses the antimeridian. Split it into separate requests.")
        xs, ys = zip(*coordinates)
        return client.validate_bounds((min(xs), min(ys), max(xs), max(ys)))
    except client.DownloadError:
        raise
    except Exception:
        raise client.DownloadError("Could not transform the extent. Check its CRS and geographic transformation.") from None


@contextmanager
def operation(label):
    with arcpy.EnvManager(autoCancelling=False):
        arcpy.SetProgressor("step", label, 0, 100, 1)
        try:
            yield
        finally:
            arcpy.ResetProgressor()


def readable_raster(path):
    raster = None
    try:
        raster = arcpy.Raster(path)
        if raster.width <= 0 or raster.height <= 0 or raster.bandCount <= 0:
            return False
        # Force a pixel read as well as reading the header; no Spatial Analyst needed.
        arcpy.RasterToNumPyArray(raster, ncols=1, nrows=1)
        return True
    except Exception:
        return False
    finally:
        del raster


def prepare_geotiff(path, target):
    """Project the staged download before the client commits the final file."""
    if not readable_raster(path):
        return False
    source = arcpy.Describe(path)
    sr = source.spatialReference
    if sr.type not in ("Projected", "Geographic"):
        raise client.DownloadError("The downloaded DEM has no known coordinate system. Leave Output Coordinate System blank.")
    if sr == target or (sr.factoryCode and sr.factoryCode == target.factoryCode):
        return True
    transforms = arcpy.ListTransformations(sr, target, source.extent)
    if not transforms and sr.GCS.datumName != target.GCS.datumName:
        raise client.DownloadError("No geographic transformation is available for the selected output coordinate system.")
    del source
    arcpy.AddMessage("Projecting DEM to " + target.name + " using bilinear resampling.")
    with tempfile.TemporaryDirectory(dir=Path(path).parent) as folder:
        projected = str(Path(folder) / "projected.tif")
        try:
            with arcpy.EnvManager(extent=None, cellSize=None, snapRaster=None, outputCoordinateSystem=target,
                                  compression="LZW", geographicTransformations=None):
                arcpy.management.ProjectRaster(path, projected, target, "BILINEAR",
                                               geographic_transform=transforms[0] if transforms else None)
        except arcpy.ExecuteError:
            raise client.DownloadError("Project Raster failed. Check the output coordinate system and transformation data.") from None
        if not readable_raster(projected):
            raise client.DownloadError("ArcGIS could not read the projected DEM.")
        os.replace(projected, path)
    return True


def download_dem(dataset, extent, output, transformation=None, output_crs=None):
    with operation("Downloading OpenTopography DEM…"):
        validate = readable_raster
        if output_crs is not None:
            if output_crs.type not in ("Projected", "Geographic"):
                raise client.DownloadError("Choose a projected or geographic output coordinate system.")
            def validate(path):
                return prepare_geotiff(path, output_crs)
        bounds = project_bounds(extent, transformation)
        arcpy.AddMessage("Dataset: " + dataset.label)
        for message in client.notices(dataset, bounds):
            arcpy.AddMessage(message)
        key = credentials.read_key()
        try:
            return client.download(dataset, bounds, key, output,
                                   validate_raster=validate,
                                   overwrite=arcpy.env.overwriteOutput,
                                   cancelled=lambda: arcpy.env.isCancelled,
                                   progress=arcpy.SetProgressorPosition)
        finally:
            key = None


def coverage_matches(output, dataset):
    if not arcpy.Exists(output):
        return False
    try:
        description = arcpy.Describe(output)
        if description.shapeType != "Polygon":
            return False
        with arcpy.da.SearchCursor(output, ["ot_code", "ot_id", "SHAPE@"]) as rows:
            found = False
            for code, identifier, shape in rows:
                if code != dataset.code or identifier != dataset.footprint_id or shape is None or shape.pointCount == 0:
                    return False
                found = True
            return found
    except Exception:
        return False


_temporary_coverage_gdb = None
_temporary_coverage_paths = {}
_temporary_coverage_outputs = {}


def show_coverage(dataset, output=None, refresh=False):
    if output:
        return _save_coverage(dataset, output, refresh)
    global _temporary_coverage_gdb
    if not _temporary_coverage_gdb or not arcpy.Exists(_temporary_coverage_gdb):
        folder = tempfile.mkdtemp(prefix="otdem-coverage-")
        _temporary_coverage_gdb = str(arcpy.management.CreateFileGDB(folder, "coverage.gdb")[0])
        _temporary_coverage_paths.clear()
        _temporary_coverage_outputs.clear()
    previous = _temporary_coverage_paths.get(dataset.code)
    if not refresh and previous and coverage_matches(previous, dataset):
        arcpy.AddMessage("Reusing temporary coverage.")
        return previous
    # A fresh destination allows refresh even while the old layer is map-locked.
    path = arcpy.CreateUniqueName("OT_" + dataset.code + "_coverage", _temporary_coverage_gdb)
    result = _save_coverage(dataset, path, refresh)
    _temporary_coverage_paths[dataset.code] = result
    _temporary_coverage_outputs.setdefault(dataset.code, set()).add(os.path.normcase(os.path.abspath(result)))
    arcpy.AddMessage("Coverage saved temporarily. Export it to a permanent geodatabase if you need to keep it.")
    return result


def _save_coverage(dataset, output, refresh=False):
    output = os.path.abspath(output)
    workspace, name = os.path.split(output)
    # A persistent geodatabase avoids truncated field names and temporary map sources.
    if not workspace.lower().endswith(".gdb") or not arcpy.Exists(workspace):
        raise client.DownloadError("Save coverage as a feature class directly in an existing file geodatabase.")
    if arcpy.ValidateTableName(name, workspace) != name:
        raise client.DownloadError("Choose a valid geodatabase feature-class name.")
    if not refresh and coverage_matches(output, dataset):
        arcpy.AddMessage("Reusing the saved coverage footprint. Enable Refresh to fetch a new snapshot.")
        return output
    if arcpy.Exists(output) and not arcpy.env.overwriteOutput:
        raise client.DownloadError("Coverage output exists. Choose a different path or enable overwrite outputs.")
    stage = os.path.join(workspace, "ot_stage_" + uuid.uuid4().hex)
    backup = os.path.join(workspace, "ot_backup_" + uuid.uuid4().hex)
    backed_up = False
    installed = False
    try:
        with operation("Loading OpenTopography coverage…"):
            payload = client.fetch(dataset.coverage_url, max_bytes=32 * 1024 * 1024,
                                   cancelled=lambda: arcpy.env.isCancelled,
                                   progress=arcpy.SetProgressorPosition)
            document = client.normalize_coverage(payload)
            # Explicit 2D schema avoids inherited Z/M settings and GeoJSON converter
            # Z-domain errors. AsShape handles GeoJSON polygon holes and multipart data.
            with arcpy.EnvManager(outputCoordinateSystem=arcpy.SpatialReference(4326), extent=None):
                arcpy.management.CreateFeatureclass(workspace, os.path.basename(stage), "POLYGON",
                                                    has_m="DISABLED", has_z="DISABLED",
                                                    spatial_reference=arcpy.SpatialReference(4326))
            for field, length in (("ot_code", 32), ("ot_id", 64), ("source_url", 512)):
                arcpy.management.AddField(stage, field, "TEXT", field_length=length)
            with arcpy.da.InsertCursor(stage, ["SHAPE@", "ot_code", "ot_id", "source_url"]) as rows:
                for feature in document["features"]:
                    client.check_cancel(lambda: arcpy.env.isCancelled)
                    shape = arcpy.AsShape(feature["geometry"], False)
                    if shape.pointCount == 0 or shape.area <= 0:
                        raise client.DownloadError("The service returned empty or degenerate coverage geometry.")
                    rows.insertRow((shape, dataset.code, dataset.footprint_id, dataset.coverage_url))
            if not coverage_matches(stage, dataset):
                raise client.DownloadError("The service returned no usable polygon coverage.")
            metadata = arcpy.metadata.Metadata(stage)
            metadata.title = dataset.label + " — coverage"
            metadata.summary = "OpenTopography footprint snapshot; coverage is not a guarantee of downloadable data."
            metadata.description = dataset.coverage_url
            metadata.save()
            del metadata
            client.check_cancel(lambda: arcpy.env.isCancelled)
            if arcpy.Exists(output):
                arcpy.management.Rename(output, backup)
                backed_up = True
            arcpy.management.Rename(stage, output)
            installed = True
            arcpy.AddMessage("Coverage is a visual guide, not a guarantee of downloadable data.")
            return output
    finally:
        if backed_up and not installed:
            try:
                arcpy.management.Rename(backup, output)
                backed_up = False
            except Exception:
                arcpy.AddWarning("Could not restore the previous coverage. Its backup is: " + backup)
        for path in ([stage] + ([backup] if installed and backed_up else [])):
            try:
                if arcpy.Exists(path):
                    arcpy.management.Delete(path)
            except Exception:
                arcpy.AddWarning("Could not remove a temporary coverage feature class: " + path)


def style_coverage(output, dataset):
    """Called after Pro adds GP outputs; never adds layers or changes the camera."""
    project = current_project()
    if project is None or project.activeMap is None:
        return
    path = os.path.normcase(os.path.abspath(output))
    matches = []
    superseded = []
    temporary_outputs = _temporary_coverage_outputs.get(dataset.code, set())
    if path not in temporary_outputs:
        temporary_outputs = set()
    for layer in project.activeMap.listLayers():
        if layer.supports("DATASOURCE"):
            source = os.path.normcase(os.path.abspath(layer.dataSource))
            if source == path:
                matches.append(layer)
            elif source in temporary_outputs:
                superseded.append(layer)
    if not matches:
        return
    layer = matches[0]
    symbology = layer.symbology
    symbology.updateRenderer("SimpleRenderer")
    symbology.renderer.symbol.color = {"RGB": [230, 100, 20, 16]}
    symbology.renderer.symbol.outlineColor = {"RGB": [230, 100, 20, 100]}
    symbology.renderer.symbol.outlineWidth = 1.5
    layer.symbology = symbology
    layer.name = dataset.label + " — coverage"
    layer.visible = True
    for duplicate in matches[1:] + superseded:
        project.activeMap.removeLayer(duplicate)


def launch_credentials():
    helper = Path(__file__).resolve().parents[1] / "manage_key.pyw"
    executable = Path(sys.prefix) / "pythonw.exe"
    if not executable.is_file():
        raise client.DownloadError("Could not locate pythonw.exe in the active ArcGIS Pro Python environment.")
    subprocess.Popen([str(executable), str(helper)], cwd=str(helper.parent),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.CREATE_NO_WINDOW)
    arcpy.AddMessage("The API-key window has opened. Save your key there, then run Download DEM.")


# Lets the toolbox detect stale adapter code without resetting session caches
# every time Pro loads a tool. Set only after this module has fully initialized.
_SOURCE_DIGEST = sha256(Path(__file__).read_bytes()).hexdigest()
