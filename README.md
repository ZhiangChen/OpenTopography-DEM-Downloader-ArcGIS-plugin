# OpenTopography DEM Downloader for ArcGIS Pro

Version **0.1.0** — Python toolbox for **ArcGIS Pro 3.7 on Windows**.
Download 18 DEM products, preview coverage, and save one API key securely in
Windows Credential Manager. Requires licensed Pro (Basic is sufficient), with
no Spatial Analyst or additional Python packages. Use Pro's Python environment.
ArcMap and older Pro releases are outside this initial release.

**Windows only:** This plugin supports ArcGIS Pro on Windows. macOS and Linux
are not supported. It is not an ArcGIS Online or ArcGIS Enterprise integration.

The release archive is [OpenTopography-ArcGIS-0.1.0.zip](dist/OpenTopography-ArcGIS-0.1.0.zip)
in the source repository's `dist` folder. The extracted package includes this
guide, the toolbox, Python modules, tool help, licenses, and validation scripts.

## Add the toolbox to an ArcGIS Pro project

1. Extract `OpenTopography-ArcGIS-0.1.0.zip` to a permanent local folder. Keep
   `OpenTopography.pyt`, `otdem`, XML help files, and `manage_key.pyw` together.
2. Open or create a project in ArcGIS Pro. On the ribbon, select **View → Catalog Pane**.
3. In the **Catalog** pane, select the **Project** tab. Right-click **Toolboxes**
   and select **Add Toolbox**.
4. Browse to the extracted **OpenTopography** folder, select
   `OpenTopography.pyt`, and click **OK**. Save the project to keep the toolbox connection.

## Open the toolbox in ArcGIS Pro

1. Open the project where you added the toolbox. If the **Catalog** pane is
   hidden, select **View → Catalog Pane**.
2. On the **Project** tab, expand **Toolboxes**, then expand
   **OpenTopography DEM Downloader** (`OpenTopography.pyt`).
3. Double-click a tool to open it in the **Geoprocessing** pane. For a single
   download, double-click **3. Download - Download DEM**.

Tools appear in one flat list, in workflow order:

- **1. Setup - Manage API Key**
- **2. Coverage - Show Dataset Coverage**
- **3. Download - Download DEM**
- **4. Batch - Batch Download DEM**
- **5. Python - Export Download Script**

### First download

1. Open **1. Setup - Manage API Key** and click **Run** to open the key window.
   Paste your key and select
   **Save / replace key**. Close the window when finished.
2. Optionally run **2. Coverage - Show Dataset Coverage** to inspect a footprint.
3. Open **3. Download - Download DEM**, choose a dataset and extent, specify an
   output `.tif` file, and optionally select **Output Coordinate System**. Click **Run**.

To update, close open tool panes, extract the new package to a permanent folder,
and add its `OpenTopography.pyt`. Remove the old toolbox connection if necessary.
Reopen ArcGIS Pro if it still shows old tools or labels. Saved API keys remain in
Windows Credential Manager. Update `TOOLBOX` in previously exported scripts if
you changed the installation folder.

Get a key from [OpenTopography](https://portal.opentopography.org/requestService?service=api).
Saving does not verify authorization. USGS products, especially 1 m, may require
additional access. See [VALIDATION.md](VALIDATION.md) for completed checks and
remaining interactive release acceptance.

Download DEM checks for a saved key before Run. If it is missing or unreadable,
the parameter error explains how to open **Manage API Key → Run**, save the key,
and reopen the downloader. This local check does not verify service authorization.

## Download DEM

| Parameter | Meaning |
| --- | --- |
| DEM dataset | Full dataset name matching QGIS; default **Copernicus Global DSM 30m**. Scripts also accept API codes such as `COP30`. |
| Download extent | Current display, layer extent, drawn rectangle, or explicit coordinates, with a known CRS. |
| Output GeoTIFF | Full `.tif`/`.tiff` path in an existing filesystem folder, outside a geodatabase. The field starts blank. Choose an output before running the tool. Selecting `memory` or `in_memory` creates a temporary GeoTIFF on disk. |
| Output Coordinate System | Optional. Use the ArcGIS Pro coordinate system picker to select a horizontal CRS, or leave blank to keep the original GeoTIFF. |

For a projected DEM, click the coordinate system button next to **Output Coordinate
System**, search for a name or WKID, and select the system for your area. For
example, WGS 84 / UTM zone 12N (EPSG 32612) covers Phoenix, Arizona.

The toolbox requests the same area from OpenTopography regardless of this setting.
If the chosen CRS differs from the downloaded raster's CRS, ArcGIS **Project Raster**
resamples the DEM locally using bilinear interpolation and calculates the new cell
size. ArcGIS selects an applicable horizontal datum transformation automatically.
Elevation units and vertical datum stay unchanged. Batch downloads and exported
scripts keep the original raster.


Geographic transformations are selected automatically. To override this, open
**Environments → Geographic Transformations → Select Transformation** and choose
a transformation from the extent's datum to WGS84. The first applicable entry is
used; unrelated entries are skipped, with a warning if automatic selection is
needed. WGS84 extents need no transformation. This setting affects only the
request extent, not the downloaded raster.

Scripts can set `arcpy.env.geographicTransformations` or use `arcpy.EnvManager`.
The optional fourth argument selects the output CRS. For example,
`arcpy.otdem.DownloadDEM("COP30", extent, output, arcpy.SpatialReference(32612))`.

The extent boundary is densely sampled and transformed to WGS84. Split antimeridian-crossing requests manually.
The requested area is a bounding rectangle, not a polygon clip or selection mask.

Downloads use a temporary file beside the output. ArcPy opens and pixel-reads
the raster before it replaces an existing output. Failure or cancellation
preserves the old raster. Overwrite follows Pro's **Overwrite outputs** setting.
Close existing raster locks before overwriting.

Selecting the ArcGIS `memory` output option automatically substitutes a unique
GeoTIFF in the system temporary folder. This is temporary disk storage, not a
RAM raster. The tool returns and displays that file normally. Export or copy it
to a permanent location if needed; saving the project does not preserve temporary data.

Connection timeout is 30 seconds and read inactivity timeout is 300 seconds.
Cancellation is checked between chunks and before committing the output; a
blocked read may take up to the timeout to return. No automatic retry, tiling,
or mosaicking is performed.

## Coverage preview

Coverage is public and needs no API key. Choose a dataset and run the tool;
there is no save-path input. The tool creates a feature class in a temporary
file geodatabase and returns it for map display and ModelBuilder.

A valid matching temporary snapshot is reused during the session. Select
**Refresh saved footprint** to fetch a fresh copy. No overwrite setting is needed.
Each dataset has its own temporary output.

When Pro adds the output to the map, it receives an orange outline and translucent
fill. Duplicate layers and older temporary previews of the same dataset in the
active map are removed. The camera and download extent remain unchanged.
Temporary data may be cleaned up later; saving a project does not make it permanent.
To keep coverage, use the layer's **Data → Export Features** command and save it
to your own geodatabase. Footprints are a visual guide, not guaranteed availability.

Outputs follow Pro's **Add output datasets to an open map** setting. If disabled,
add the output manually. Standalone scripts require no open map; automatic
styling runs only inside Pro.

## Dataset codes

| Code | Dataset |
| --- | --- |
| ANADEM | Agência Nacional de Águas DEM, South America, 30 m |
| AW3D30 | ALOS World 3D, 30 m |
| AW3D30_E | ALOS World 3D Ellipsoidal, 30 m |
| COP30 | Copernicus Global DSM, 30 m (default) |
| COP90 | Copernicus Global DSM, 90 m |
| EU_DTM | Europe DTM, 30 m |
| GEBCOIceTopo | GEBCO ice topography/bathymetry, 500 m |
| GEBCOSubIceTopo | GEBCO sub-ice topography/bathymetry, 500 m |
| GEDI_L3 | GEDI Level 3, 1 km |
| SRTM15Plus | Global bathymetry/topography, 500 m |
| GEDTM30 | Global Ensemble DTM, 30 m |
| NASADEM | NASADEM, 30 m |
| SRTMGL1 | SRTM, 30 m |
| SRTMGL3 | SRTM, 90 m |
| SRTMGL1_E | SRTM Ellipsoidal, 30 m |
| USGS30m | USGS 3DEP, 1 arc-second (~30 m) |
| USGS10m | USGS 3DEP, 1/3 arc-second (~10 m) |
| USGS1m | USGS 3DEP, 1 m |

USGS notices show 225,000 km² (30 m), 25,000 km² (10 m), and 250 km² (1 m).
The service remains authoritative for limits and authorization; smaller requests
can still time out. See the [API documentation](https://portal.opentopography.org/apidocs/).

## Credentials and scripting

One generic Windows credential is stored under the current user's account at
`OpenTopographyDEMDownloader/ArcGISPro/APIKey`. The separate window has masked
entry, save/replace/remove actions, and saved status showing only the final four
characters. Manage API Key has no secret parameters and is interactive only.

Scripts and batch jobs use that saved key without prompting; provision it under
the same Windows account and logon context as the job. Removing it does not
revoke the key at OpenTopography. Active requests retain their initial key;
replacement affects subsequent requests.

The plugin does not save keys in project files, toolbox inputs, or logs. Other
programs running as your user can access saved credentials. The service requires
the key in its HTTPS query; external network diagnostics and server logs are
outside the plugin's control. Do not enable HTTP debug logging with real keys.

```python
import arcpy

arcpy.ImportToolbox(r"C:\Tools\OpenTopography\OpenTopography.pyt")
extent = arcpy.Extent(-111.96, 33.42, -111.95, 33.43,
                      spatial_reference=arcpy.SpatialReference(4326))
result = arcpy.otdem.DownloadDEM("COP30", extent, r"C:\Data\dem.tif")
print(result[0])
coverage = arcpy.otdem.ShowDatasetCoverage("COP30", False)
print(coverage[0])
```

The coverage tool now accepts only `dataset` and optional `refresh`. Remove the
old save-path argument from existing scripts and recreate old ModelBuilder tool
instances if they still contain that parameter.

Download DEM supports ModelBuilder and ArcPy execution. No API key is a model
or batch parameter. Requests uses normal
system/environment proxy discovery; portal-only proxy configuration may need
system configuration. TLS verification remains enabled.

## Batch downloads and Python export

**Batch Download DEM** downloads selected datasets sequentially for one extent.
Choose the datasets, extent and an existing output folder. Each run chooses
unique GeoTIFF filenames, preserving earlier downloads. The returned CSV report
lists each job's dataset, output path, status and message. Add successful rasters
to the map using the paths in the report.

**Continue after a failed download** is enabled by default. Disable it to skip
remaining jobs after the first failure. Cancellation always stops processing.
Successful files are kept if a later job fails; the tool reports failure rather
than presenting partial completion as complete success. A missing API key stops
the batch before any downloads. The report is flushed after each job.

**Export Download Script** saves the selected datasets and extent to an editable
`.py` file without downloading anything or reading the key. It records the
toolbox location, extent CRS, Geographic Transformations and Overwrite Outputs
environment settings. Run it with licensed ArcGIS Pro Python under the Windows
account where you saved the key. Keep the plugin installed; update `TOOLBOX` in
the script if you move it. Existing scripts are replaced only when ArcGIS Pro's
**Overwrite Outputs** setting is enabled. Otherwise choose a new filename.

- **DEM download folder (used when the script runs):** where the script will save
  DEM GeoTIFFs later.
- **Save Python script as (.py):** full path and filename for the script saved now.
  Clicking Run in the export tool creates only this script.

Folder and script path problems appear as warnings in the parameter panel and
are checked again on every run. If you recreate a missing folder or remove a
conflicting file, click Run again. Invalid paths still stop execution before
any downloads or script writes.

The script's `JOBS` list can be edited for different datasets, extents and output
paths per job. Bounds are `[xmin, ymin, xmax, ymax]` in each job's `crs_wkt`.
Unlike the interactive batch tool, exported scripts retain explicit output paths
for reproducibility: reruns follow the captured `OVERWRITE` setting. Review this
setting before running. Each run creates a new CSV report beside the script and
returns exit code 1 if any download fails, or 0 on success.

### Run an exported script inside ArcGIS Pro

Open **Analysis → Python → Python Window** and run the following, replacing the
script path with your saved file:

```python
import runpy

script = runpy.run_path(r"C:\Data\download.py", run_name="ot_download")
status = script["main"]()
print("Download status:", status)
```

Loading the file with `runpy.run_path` alone does not start downloads in this
example: call `main()` as shown. Using the `ot_download` name avoids the script's
command-line `sys.exit` call inside ArcGIS Pro. Status `0` means all jobs succeeded;
`1` means at least one failed. Setup errors can raise an exception before a report
is created. You can also run these lines in an ArcGIS Pro notebook.

Alternatively, paste the contents of a newly exported script into a notebook
cell and run it directly. The generated code handles notebook cells without
`__file__` and prints the status instead of calling `sys.exit`. Notebook reports
go to `NOTEBOOK_REPORT_FOLDER`, initially the folder where you exported the
script. Edit that setting if needed. Older exports that raise
`NameError: name '__file__' is not defined` should be re-exported with a new
filename, or loaded from their saved file using the `runpy` example above.

The script saves files to disk; it does not automatically add the DEMs to the map.
Use **Add Data**, selecting the successful output paths listed in the CSV report.

### Run an exported script from PowerShell

Use ArcGIS Pro's Python executable, which includes ArcPy. No separate command
prompt shortcut is required. For the default ArcGIS Pro installation:

```powershell
& 'C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe' 'C:\Data\download.py'
$LASTEXITCODE
```

Change the executable path if ArcGIS Pro is installed elsewhere. Running plain
`python download.py` may use another Python installation and produce
`ModuleNotFoundError: No module named 'arcpy'`. Do not install ArcPy using pip;
use the licensed ArcGIS Pro environment. Save the key under the same Windows
account that runs the script. The CSV report is saved beside the script, so that
folder must be writable.

These dedicated tools complement ArcGIS Pro's native Batch and History Python
export options. Native UI workflows still require interactive acceptance testing;
the dedicated tools and exported scripts are tested with offline raster fixtures.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| `No module named 'arcpy'` | Use the explicit ArcGIS Pro Python command above, or run inside Pro's Python Window. |
| Product license has not been initialized | Open and sign in to licensed ArcGIS Pro, then retry with its Python environment. |
| Missing API key or “Fix the missing or invalid parameters” | Inspect the red error icon beside the parameter. For a key error, open Manage API Key, click Run, save the key, then reopen Download DEM. |
| Access denied | Check your key and authorization for the selected dataset. Saving a key does not verify access. |
| Output already exists | Choose a new file or intentionally enable Overwrite Outputs. This also controls replacement of exported `.py` files. Generated scripts use their captured `OVERWRITE` setting for DEM files. |
| Temporary output already exists after an update | Reopen the tool. Current code chooses a new name for completed plugin-generated temporary GeoTIFFs. |
| DEM edges do not exactly match the drawn rectangle | The service's raster grid may not align with arbitrary rectangle coordinates. Reprojection can also change grid alignment. Check actual raster bounds and pixel size before treating this as a terrain shift. |
| Timeout or incomplete batch | Try a smaller extent. Review the batch CSV; successful downloads remain available after later failures. There is no automatic retry. |
| Exported script cannot find the toolbox | Update its `TOOLBOX` path and keep the extracted package's files together. |
| Old labels or parameter fields remain visible | Close the tool pane and refresh or re-add the toolbox. Restart Pro if its cached code persists. |

## Development

The toolbox delegates to `otdem`: catalog, HTTP/validation, credentials, and ArcPy
integration. QGIS is neither modified nor required at runtime.
See [NOTICE.md](NOTICE.md) for attribution and licensing.

In PowerShell, from this repository directory, select the licensed interpreter:

```powershell
$proPython = 'C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe'
& $proPython -m unittest discover -s tests -v
# Optional disposable Windows credential round trip; never uses your real key:
$env:OTDEM_TEST_CREDENTIALS = '1'
& $proPython -m unittest discover -s tests -v
# Licensed ArcPy execution against local fixtures:
& $proPython tests/arcgis_smoke.py
# Batch jobs and generated scripts, with offline fixtures:
& $proPython tests/automation_smoke.py
# Public coverage checks (no API key); optional licensed feature-class conversion:
& $proPython tests/public_coverage.py --arcgis
# Explicit saved-key live checks:
& $proPython tests/arcgis_smoke.py --live
& $proPython tests/arcgis_smoke.py --live --usgs USGS30m
# Generate help and release ZIP:
& $proPython tools/build_release.py
```

If ArcPy reports an uninitialized product license, start/sign in to licensed Pro
and use its Python environment. Sandboxed processes may lack license access.

After updating an installed toolbox, close its open tool pane and reopen it.
If Pro still shows an old error or interface, restart Pro once to clear its
cached toolbox code. The toolbox refreshes the dataset catalog when loaded so
full dataset names are resolved correctly after updates.

## Acknowledgment

This project was funded by [OpenTopography](https://opentopography.org/).
OpenTopography receives [core support](https://opentopography.org/media) from the
National Science Foundation under award numbers 2410799, 2410800, and 2410801.
