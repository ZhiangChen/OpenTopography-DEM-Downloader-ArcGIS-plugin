"""Batch execution and reproducible Python exports; never serialize credentials."""
import csv
import os
from pathlib import Path
from pprint import pformat
import tempfile

import arcpy

from . import arcgis, client, credentials
from .catalog import get_dataset


def clean_path(value):
    """Accept pasted quoted Windows paths without treating quotes as filename characters."""
    value = str(value or "").strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    return os.path.expandvars(os.path.expanduser(value))


def folder_error(value):
    value = clean_path(value)
    folder = Path(value)
    if not value or not folder.is_absolute():
        return "Choose a full folder path, for example C:\\Data\\DEMs."
    if folder.is_file():
        return "Choose a folder for the DEM downloads, not a file."
    if not folder.is_dir():
        return "This DEM download folder does not exist. Create it or browse to an existing folder: " + str(folder)
    if any(p.suffix.lower() == ".gdb" for p in (folder, *folder.parents)):
        return "Choose a normal disk folder, outside a geodatabase."
    return None


def script_error(value, overwrite=False):
    path = Path(clean_path(value))
    if not path.is_absolute():
        return "Choose a full Python file path, for example C:\\Data\\download.py."
    if path.is_dir():
        return "Include a filename ending in .py, not just a folder, for example C:\\Data\\download.py."
    if path.suffix.lower() != ".py":
        return "The Python script filename must end in .py."
    if not path.parent.is_dir():
        return "The script's parent folder does not exist: " + str(path.parent)
    if path.exists() and not overwrite:
        return "This Python file already exists. Choose a new filename or enable Overwrite Outputs to replace it."
    return None


def make_jobs(datasets, extent, folder):
    error = folder_error(folder)
    if error:
        raise client.DownloadError(error)
    folder = Path(clean_path(folder))
    if extent.spatialReference is None or extent.spatialReference.name == "Unknown":
        raise client.DownloadError("Set the download extent's coordinate system.")
    jobs = []
    for index, value in enumerate(datasets, 1):
        dataset = get_dataset(str(value))
        jobs.append({"dataset": dataset.code,
                     "bounds": [extent.XMin, extent.YMin, extent.XMax, extent.YMax],
                     "crs_wkt": extent.spatialReference.exportToString(),
                     "output": str(folder / f"{index:03d}_{dataset.code}.tif")})
    if not jobs:
        raise client.DownloadError("Choose at least one DEM dataset.")
    return jobs


def run_jobs(jobs, report, continue_on_error=True):
    """Sequential jobs; durable report, no secret values, no swallowed cancellation.

    Existing output behavior follows arcpy.env.overwriteOutput. Returns failures.
    Reports use exclusive creation, so an earlier run's report is never lost.
    """
    credentials.read_key()  # Fail once, before starting any downloads.
    failures = 0
    with Path(report).open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["job", "dataset", "output", "status", "message"])
        writer.writeheader()
        stream.flush()
        with arcpy.EnvManager(autoCancelling=False):
            stopped = False
            for index, job in enumerate(jobs, 1):
                row = {"job": index, "dataset": job["dataset"], "output": job["output"],
                       "status": "skipped", "message": "Not run after an earlier failure."}
                if not stopped:
                    try:
                        client.check_cancel(lambda: arcpy.env.isCancelled)
                        sr = arcpy.SpatialReference()
                        sr.loadFromString(job["crs_wkt"])
                        extent = arcpy.Extent(*job["bounds"], spatial_reference=sr)
                        arcpy.AddMessage(f"Job {index}/{len(jobs)}: {job['dataset']}")
                        row["output"] = arcgis.download_dem(get_dataset(job["dataset"]), extent, job["output"])
                        row.update(status="success", message="Downloaded")
                    except client.Cancelled:
                        row.update(status="cancelled", message="Operation cancelled.")
                        writer.writerow(row)
                        stream.flush()
                        raise
                    except (client.DownloadError, ValueError) as error:
                        failures += 1
                        row.update(status="failed", message=str(error))
                        arcpy.AddWarning(f"Job {index}: {error}")
                        stopped = not continue_on_error
                    except Exception:
                        failures += 1
                        row.update(status="failed", message="Unexpected failure. Check the output path and coordinate system.")
                        arcpy.AddWarning(f"Job {index}: {row['message']}")
                        stopped = not continue_on_error
                writer.writerow(row)
                stream.flush()
    arcpy.AddMessage("Batch report: " + str(report))
    return failures


def export_script(path, jobs, toolbox, transformations, overwrite, continue_on_error):
    """Write runnable source using Python literal quoting, without executing jobs."""
    error = script_error(path, overwrite)
    if error:
        raise client.DownloadError(error)
    path = Path(clean_path(path))
    source = f'''# Generated by OpenTopography DEM Downloader. No API key is embedded.
# Run using licensed ArcGIS Pro Python under the account with the saved key.
# Keep the plugin installed; update TOOLBOX if you move it.
# You can also paste this script into an ArcGIS Pro notebook cell.
from pathlib import Path
import sys
import uuid
import arcpy

TOOLBOX = {str(toolbox)!r}
# Each job can have its own dataset, bounds, CRS and output path.
# Bounds are xmin, ymin, xmax, ymax in that job's CRS.
JOBS = {pformat(jobs, sort_dicts=False)}
TRANSFORMATIONS = {transformations!r}
OVERWRITE = {bool(overwrite)!r}
CONTINUE_ON_ERROR = {bool(continue_on_error)!r}
# Notebook cells have no __file__; save their reports in this folder instead.
NOTEBOOK_REPORT_FOLDER = {str(path.parent)!r}

def main():
    arcpy.ImportToolbox(TOOLBOX)
    sys.path.insert(0, str(Path(TOOLBOX).parent))
    from otdem.automation import run_jobs
    report_folder = Path(__file__).resolve().parent if "__file__" in globals() else Path(NOTEBOOK_REPORT_FOLDER)
    report = report_folder / ("batch_report_" + uuid.uuid4().hex + ".csv")
    with arcpy.EnvManager(geographicTransformations=TRANSFORMATIONS,
                          overwriteOutput=OVERWRITE):
        failures = run_jobs(JOBS, report, CONTINUE_ON_ERROR)
    print("Report:", report)
    return 1 if failures else 0

if __name__ == "__main__":
    status = main()
    if "__file__" in globals():
        sys.exit(status)
    print("Download status:", status)
'''
    # Write completely before replacing an existing script. Match Pro's native
    # overwrite validation instead of rejecting a path Pro has already allowed.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(source)
        if overwrite:
            os.replace(temporary, path)
        else:
            os.rename(temporary, path)
    except FileExistsError:
        raise client.DownloadError("The Python file already exists. Choose a new filename or enable Overwrite Outputs.") from None
    except OSError:
        raise client.DownloadError("Could not save the Python script. Check folder permissions and file locks.") from None
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
    return str(path)
