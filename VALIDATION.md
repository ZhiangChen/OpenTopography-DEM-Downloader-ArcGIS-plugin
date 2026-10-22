# Validation record — 2026-10-21

Target: ArcGIS Pro 3.7.0.1901 on Windows; bundled Python 3.13.

## Completed

- Dedicated Batch Download DEM and Export Download Script tools exercised through
  licensed ArcPy with offline raster fixtures. Batch reruns preserve earlier files;
  reports cover successes, partial failure, stop-on-error, and cancellation.
- Exported Python executed in a fresh licensed Python process with mocked credentials
  and network, including paths containing spaces and apostrophes, toolbox loading,
  and restoration of the chosen geographic transformation. Export itself needs no
  saved key or network. Existing Python scripts are protected from replacement.
- Geographic Transformations environment tested with direct, reverse, and compound
  names, irrelevant entries, automatic fallback and WGS84 extents.

- 23 automated tests: catalog routes, invalid bounds, ANADEM checks, fixed errors,
  secret-safe diagnostics, timeouts, cancellation, malformed coverage, overwrite,
  preservation of existing rasters, and temporary-file cleanup.
- Windows Credential Manager save/read/replace/remove against a unique disposable
  target, without reading or changing the real saved API key.
- Missing-key validation gives setup instructions before execution, clears when
  a key becomes available, preserves unrelated parameter errors, and sends no
  network request. Checked with mocked credentials and real ArcGIS parameters.
- Licensed ArcPy toolbox execution with synthetic GeoTIFF/GeoJSON: raster output,
  path-free temporary coverage creation, per-dataset outputs, cached reuse, and
  refresh with overwrite disabled. The coverage tool exposes only dataset and
  refresh inputs, plus a derived output.
- Simulated a cached adapter requiring the removed save-path argument; toolbox
  loading refreshes changed adapter code and preserves caches on unchanged loads.
  Live SRTM15+ coverage creation and reuse passed through the path-free toolbox.
- Simulated stale code-only catalog replaced on toolbox load; full USGS 10 m
  dataset name executes with a raster fixture. Default disk output and both
  memory/in_memory selections checked in the licensed runtime: each memory
  selection produces a distinct readable temporary GeoTIFF on disk.
- Geographic, Web Mercator, and NAD83 datum transformation, unknown CRS and invalid
  antimeridian bounds rejection, and raster pixel reading without Spatial Analyst.
- All 18 public footprint endpoints fetched and validated without an API key.
  Live COP30 and GEDTM30 payloads successfully converted to ArcGIS feature classes.
  GEDTM30 has slight longitude edge overshoots; these are clipped within a 0.002°
  tolerance rather than wrapping polygons across the world.

Authenticated DEM service requests were not run in these tests. The real API key
and QGIS credential store were not accessed.

## Remaining interactive and authorized live acceptance checks

- Credential window layout and first-use workflow in the desktop session.
- Current display, layer, drawn and manual extents through the geoprocessing UI;
  datum-transformation selection.
- Output auto-add preference; orange symbology; duplicate suppression after
  refreshing temporary coverage; export to permanent storage and reopen project.
- ModelBuilder chaining and geoprocessing batch runs with unique output paths.
- Cancel a delayed real request and verify no output is committed.
- Inspect Pro history and copied commands: no key in tool inputs or messages.
- Small COP30 live download and each USGS product permitted by the user's key.
  Missing service authorization is distinct from an implementation failure.

`python tests/arcgis_smoke.py` runs offline checks. Add `--live` for a saved-key
download and public coverage request. See README for optional USGS selection.
This is a testable initial release, not a claim that all UI acceptance is complete.
