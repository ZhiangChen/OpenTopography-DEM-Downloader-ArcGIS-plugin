"""Network and geometry validation without ArcPy or UI dependencies."""
import json
import math
import os
from pathlib import Path
import tempfile

import requests


class DownloadError(Exception):
    """Safe, user-facing error. Never include request URLs or server bodies."""


class Cancelled(DownloadError):
    pass


def check_cancel(cancelled):
    if cancelled():
        raise Cancelled("Operation cancelled.")


def validate_bounds(bounds):
    west, south, east, north = bounds
    if not (all(math.isfinite(v) for v in bounds)
            and -180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise DownloadError("Use a non-empty extent with valid longitude/latitude bounds. "
                            "Split antimeridian-crossing areas into separate requests.")
    return bounds


def notices(dataset, bounds):
    west, south, east, north = validate_bounds(bounds)
    messages = []
    if dataset.area_limit_km2:
        messages.append(f"Maximum request area: {dataset.area_limit_km2:,} km²; "
                        "OpenTopography enforces this limit.")
    if dataset.code.startswith("USGS"):
        messages.append("USGS coverage and access depend on API-key authorization and service availability.")
    if dataset.code == "USGS1m":
        messages.append("USGS 1 m requires an authorized API key; coverage varies.")
    if dataset.code == "ANADEM":
        aw, ass, ae, an = -82.51655, -56.51552, -34.72655, 14.07948
        if east <= aw or west >= ae or north <= ass or south >= an:
            raise DownloadError("The extent is outside ANADEM's South America coverage.")
        if west < aw or south < ass or east > ae or north > an:
            messages.append("The extent extends beyond ANADEM coverage; only available data will be returned.")
    return messages


def request_parameters(dataset, bounds, key):
    west, south, east, north = validate_bounds(bounds)
    return {dataset.parameter: dataset.code, "west": west, "south": south,
            "east": east, "north": north, "outputFormat": "GTiff", "API_Key": key}


def check_status(status):
    if 200 <= status < 300:
        return
    if status in (401, 403):
        raise DownloadError("Access denied. Check your API key and authorization for this dataset.")
    if status == 429:
        raise DownloadError("The service rate limit was reached. Wait before retrying.")
    if status in (400, 404, 413, 422):
        raise DownloadError("The service rejected the request. Check coverage, extent size, and dataset access.")
    raise DownloadError("The service is unavailable or returned an unexpected response. Try again later.")


def fetch(url, *, params=None, cancelled=lambda: False, progress=lambda n: None,
          sink=None, max_bytes=None, session=None):
    """One HTTPS request; bounded reads, no redirects/retries or raw diagnostics."""
    check_cancel(cancelled)
    own_session = session is None
    session = session or requests.Session()
    content = bytearray()
    try:
        with session.get(url, params=params, stream=True, timeout=(30, 300),
                         allow_redirects=False) as response:
            check_status(response.status_code)
            try:
                total = max(0, int(response.headers.get("Content-Length", 0)))
            except (TypeError, ValueError):
                total = 0
            received = 0
            for chunk in response.iter_content(chunk_size=256 * 1024):
                check_cancel(cancelled)
                if not chunk:
                    continue
                received += len(chunk)
                if max_bytes is not None and received > max_bytes:
                    raise DownloadError("The coverage response is too large to load safely.")
                if sink:
                    sink.write(chunk)
                else:
                    content.extend(chunk)
                if total:
                    progress(min(99, int(100 * received / total)))
            check_cancel(cancelled)
            if received == 0:
                raise DownloadError("The service returned an empty response.")
            return bytes(content)
    except requests.exceptions.Timeout:
        raise DownloadError("The request timed out. Try a smaller extent or retry when the service is available.") from None
    except requests.exceptions.RequestException:
        raise DownloadError("The transfer failed. Check your connection, proxy settings, and service availability.") from None
    finally:
        if own_session:
            session.close()


def download(dataset, bounds, key, output, *, validate_raster, overwrite=False,
             cancelled=lambda: False, progress=lambda n: None, session=None):
    output = Path(output).absolute()
    if output.suffix.lower() not in (".tif", ".tiff"):
        raise DownloadError("Choose a GeoTIFF output ending in .tif or .tiff, outside a geodatabase.")
    if not output.parent.is_dir() or any(p.suffix.lower() == ".gdb" for p in output.parents):
        raise DownloadError("Choose an existing filesystem folder for the output GeoTIFF.")
    if output.exists() and not overwrite:
        raise DownloadError("Output already exists. Choose another path or enable overwrite outputs.")
    notices(dataset, bounds)
    params = request_parameters(dataset, bounds, key)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".otdem-", suffix=".tif", delete=False) as stream:
            temporary = Path(stream.name)
            fetch("https://portal.opentopography.org/API/" + dataset.endpoint,
                  params=params, sink=stream, cancelled=cancelled, progress=progress, session=session)
        check_cancel(cancelled)
        if not validate_raster(str(temporary)):
            raise DownloadError("No readable raster was returned. Check dataset coverage, request-area limits, "
                                "API-key authorization, and service availability.")
        check_cancel(cancelled)
        # On Windows rename refuses an existing target; replace honors overwrite.
        if overwrite:
            os.replace(temporary, output)
        else:
            os.rename(temporary, output)
        progress(100)
        return str(output)
    except OSError:
        raise DownloadError("Could not write the raster. Check folder permissions, disk space, and output file locks.") from None
    finally:
        params.clear()
        key = None
        if temporary:
            for path in (temporary, Path(str(temporary) + ".aux.xml"), Path(str(temporary) + ".ovr")):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass


def normalize_coverage(payload):
    try:
        doc = json.loads(payload)
        if not isinstance(doc, dict):
            raise ValueError()
        kind = doc.get("type")
        if kind in ("Polygon", "MultiPolygon"):
            features = [{"type": "Feature", "properties": {}, "geometry": doc}]
        elif kind == "Feature":
            features = [doc]
        elif kind == "FeatureCollection":
            features = doc["features"]
        else:
            raise ValueError()
        if not isinstance(features, list) or not features:
            raise ValueError()
        clean = []
        for feature in features:
            geometry = feature["geometry"]
            if geometry["type"] not in ("Polygon", "MultiPolygon"):
                raise ValueError()
            polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
            if not polygons:
                raise ValueError()
            for polygon in polygons:
                if not polygon:
                    raise ValueError()
                for ring in polygon:
                    if len(ring) < 4 or ring[0] != ring[-1]:
                        raise ValueError()
                    for point in ring:
                        if len(point) < 2 or not all(isinstance(v, (float, int)) and math.isfinite(v) for v in point):
                            raise ValueError()
                        # OT's GEDTM30 footprint has raster-edge vertices at
                        # -180.00125 / 180.00075. Clip only this small edge excess;
                        # wrapping would turn a tiny polygon into a world-wide one.
                        if not (-180.002 <= point[0] <= 180.002 and -90 <= point[1] <= 90):
                            raise ValueError()
                        point[0] = min(180, max(-180, point[0]))
            clean.append({"type": "Feature", "properties": {}, "geometry": geometry})
        return {"type": "FeatureCollection", "features": clean}
    except (ValueError, TypeError, KeyError, IndexError):
        raise DownloadError("The coverage service did not return valid, non-empty polygon GeoJSON.") from None
