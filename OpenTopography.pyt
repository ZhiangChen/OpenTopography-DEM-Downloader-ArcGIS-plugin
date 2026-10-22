# -*- coding: utf-8 -*-
"""OpenTopography tools for ArcGIS Pro 3.7. See README.md for setup."""
import os
import importlib
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import uuid
import re

import arcpy

# Pro can import a toolbox without adding its directory to sys.path.
ROOT = str(Path(__file__).resolve().parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from otdem import arcgis
from otdem import catalog
from otdem import automation
from otdem.client import DownloadError

# Reload the ArcPy adapter only after its source changes. Pro can otherwise
# combine a freshly loaded toolbox with an old function signature in memory.
# Unchanged loads preserve temporary coverage caches for the current session.
if getattr(arcgis, "_SOURCE_DIGEST", None) != sha256(Path(arcgis.__file__).read_bytes()).hexdigest():
    importlib.reload(arcgis)

# Pro reloads the .pyt but retains imported modules across tool executions.
# Refresh this data-only module so a toolbox update cannot leave the old
# code-only resolver paired with the new full-name parameter list.
importlib.reload(catalog)
DATASETS = catalog.DATASETS
get_dataset = catalog.get_dataset


def output_path_error(output):
    path = Path(output)
    if not path.is_absolute():
        return ("Choose a full path to a GeoTIFF in a folder on disk, for example "
                r"C:\Data\test.tif, or select memory for temporary storage.")
    if path.suffix.lower() not in (".tif", ".tiff"):
        return "Choose a .tif or .tiff file outside a geodatabase."
    if any(parent.suffix.lower() == ".gdb" for parent in path.parents) or not path.parent.is_dir():
        return "Choose an existing filesystem folder for the output GeoTIFF, outside a geodatabase."
    return None


def normalize_memory_output(parameter):
    """Resolve memory outputs and renew completed plugin-generated temp paths."""
    value = parameter.valueAsText
    if not value:
        return
    path = Path(value)
    memory_selected = value.replace("\\", "/").split("/", 1)[0].lower() in ("memory", "in_memory")
    completed_temporary = (
        path.parent == Path(tempfile.gettempdir())
        and re.fullmatch(r"otdem_temp_[0-9a-f]{32}\.tif", path.name) is not None
        and path.exists()
    )
    if memory_selected or completed_temporary:
        parameter.value = str(Path(tempfile.gettempdir()) / ("otdem_temp_" + uuid.uuid4().hex + ".tif"))


def dataset_parameter():
    parameter = arcpy.Parameter(displayName="DEM dataset", name="dataset", datatype="GPString",
                                parameterType="Required", direction="Input")
    parameter.filter.type = "ValueList"
    parameter.filter.list = [dataset.label for dataset in DATASETS]
    parameter.value = get_dataset("COP30").label
    return parameter


def normalize_dataset_parameter(parameter):
    # Normalize existing script/model codes before Pro validates the name list.
    if parameter.valueAsText:
        try:
            label = get_dataset(parameter.valueAsText).label
        except ValueError:
            return
        if parameter.valueAsText != label:
            parameter.value = label


def credential_guidance(error):
    return (str(error) + "\nTo fix this: open OpenTopography DEM Downloader > Manage API Key, "
            "click Run, paste your key, and click Save / replace key. "
            "Then reopen Download DEM. Use Get an OpenTopography API key in that window if you need a key.")


def safe_execute(action):
    try:
        return action()
    except arcgis.credentials.CredentialError as error:
        arcpy.AddError(credential_guidance(error))
        raise arcpy.ExecuteError from None
    except (DownloadError, ValueError) as error:
        arcpy.AddError(str(error))
        raise arcpy.ExecuteError from None
    except Exception as error:
        # Never forward a request exception or its potentially secret-bearing URL.
        arcpy.AddError("Operation failed (" + type(error).__name__ + "). Check output permissions and locks, your coordinate system, "
                       "and service availability. See the toolbox README for troubleshooting.")
        raise arcpy.ExecuteError from None


class Toolbox:
    def __init__(self):
        self.label = "OpenTopography DEM Downloader"
        self.alias = "otdem"
        self.tools = [ManageAPIKey, ShowDatasetCoverage, DownloadDEM, BatchDownloadDEM, ExportDownloadScript]


class DownloadDEM:
    def __init__(self):
        self.label = "3. Download - Download DEM"
        self.description = "Download an OpenTopography GeoTIFF for an extent. Save your key with Manage API Key first."
        self.canRunInBackground = False
        self._credential_error = None

    def getParameterInfo(self):
        dataset = dataset_parameter()
        extent = arcpy.Parameter(displayName="Download extent (with coordinate system)", name="extent",
                                 datatype="GPExtent", parameterType="Required", direction="Input")
        output = arcpy.Parameter(displayName="Output GeoTIFF", name="out_raster", datatype="DERasterDataset",
                                 parameterType="Required", direction="Output")
        return [dataset, extent, output]

    def isLicensed(self):
        return True

    def updateParameters(self, parameters):
        normalize_dataset_parameter(parameters[0])
        normalize_memory_output(parameters[2])
        if not parameters[2].altered:
            project = arcgis.current_project()
            folder = project.homeFolder if project else arcpy.env.scratchFolder
            if folder and Path(folder).is_dir():
                try:
                    code = get_dataset(parameters[0].valueAsText).code
                except ValueError:
                    return
                parameters[2].value = arcpy.CreateUniqueName(code + ".tif", folder)

    def updateMessages(self, parameters):
        # Display an actionable validation error before Run, without ever making
        # the key a GP parameter or contacting the download service.
        dataset = parameters[0]
        if self._credential_error and dataset.message == self._credential_error:
            dataset.clearMessage()
        self._credential_error = None
        if dataset.valueAsText and not dataset.hasError():
            try:
                arcgis.credentials.read_key()
            except arcgis.credentials.CredentialError as error:
                self._credential_error = credential_guidance(error)
                dataset.setErrorMessage(self._credential_error)
        output = parameters[2].valueAsText
        if output:
            error = output_path_error(output)
            if error:
                parameters[2].setErrorMessage(error)

    def execute(self, parameters, messages):
        def run():
            normalize_memory_output(parameters[2])
            error = output_path_error(parameters[2].valueAsText)
            if error:
                raise ValueError(error)
            output = Path(parameters[2].valueAsText)
            if output.parent == Path(tempfile.gettempdir()) and output.name.startswith("otdem_temp_"):
                arcpy.AddMessage("Memory output uses a temporary GeoTIFF on disk. Export or copy the raster to keep it permanently.")
            result = arcgis.download_dem(get_dataset(parameters[0].valueAsText), parameters[1].value,
                                        parameters[2].valueAsText)
            parameters[2].value = result
        safe_execute(run)


class ShowDatasetCoverage:
    def __init__(self):
        self.label = "2. Coverage - Show Dataset Coverage"
        self.description = "Save a public footprint snapshot and display it in the map. No API key is required."
        self.canRunInBackground = False

    def getParameterInfo(self):
        dataset = dataset_parameter()
        refresh = arcpy.Parameter(displayName="Refresh saved footprint", name="refresh", datatype="GPBoolean",
                                  parameterType="Optional", direction="Input")
        refresh.value = False
        derived = arcpy.Parameter(displayName="Output coverage", name="out_coverage",
                                  datatype="DEFeatureClass", parameterType="Derived", direction="Output")
        return [dataset, refresh, derived]

    def isLicensed(self):
        return True

    def updateParameters(self, parameters):
        normalize_dataset_parameter(parameters[0])

    def updateMessages(self, parameters):
        return

    def execute(self, parameters, messages):
        def run():
            parameters[2].value = arcgis.show_coverage(get_dataset(parameters[0].valueAsText),
                                                      refresh=bool(parameters[1].value))
        safe_execute(run)

    def postExecute(self, parameters):
        try:
            arcgis.style_coverage(parameters[2].valueAsText, get_dataset(parameters[0].valueAsText))
        except Exception:
            arcpy.AddWarning("Coverage was saved, but automatic map styling failed. Add the output feature class to the map manually.")


class ManageAPIKey:
    def __init__(self):
        self.label = "1. Setup - Manage API Key"
        self.description = "Click Run to open the API key window, then save, replace, or remove your key."
        self.canRunInBackground = False

    def getParameterInfo(self):
        return []

    def isLicensed(self):
        return True

    def execute(self, parameters, messages):
        safe_execute(arcgis.launch_credentials)


def automation_parameters():
    datasets = arcpy.Parameter(displayName="DEM datasets", name="datasets", datatype="GPString",
                               parameterType="Required", direction="Input", multiValue=True)
    datasets.filter.type = "ValueList"
    datasets.filter.list = [dataset.label for dataset in DATASETS]
    datasets.values = [get_dataset("COP30").label]
    extent = arcpy.Parameter(displayName="Download extent (with coordinate system)", name="extent",
                             datatype="GPExtent", parameterType="Required", direction="Input")
    folder = arcpy.Parameter(displayName="Output folder", name="output_folder", datatype="DEFolder",
                             parameterType="Required", direction="Input")
    keep_going = arcpy.Parameter(displayName="Continue after a failed download", name="continue_on_error",
                                 datatype="GPBoolean", parameterType="Optional", direction="Input")
    keep_going.value = True
    return [datasets, extent, folder, keep_going]


def normalize_automation_parameters(self, parameters):
    if parameters[0].values:
        try:
            labels = [get_dataset(str(value)).label for value in parameters[0].values]
        except ValueError:
            return
        if labels != [str(value) for value in parameters[0].values]:
            parameters[0].values = labels


class BatchDownloadDEM:
    updateParameters = normalize_automation_parameters

    def __init__(self):
        self.label = "4. Batch - Batch Download DEM"
        self.description = "Download selected datasets for one extent. Uses unique output names and writes a CSV results report."
        self.canRunInBackground = False

    def getParameterInfo(self):
        parameters = automation_parameters()
        report = arcpy.Parameter(displayName="Batch report", name="report", datatype="DEFile",
                                 parameterType="Derived", direction="Output")
        return parameters + [report]

    def execute(self, parameters, messages):
        def run():
            jobs = automation.make_jobs(parameters[0].values, parameters[1].value, parameters[2].valueAsText)
            for job in jobs:
                path = Path(job["output"])
                job["output"] = arcpy.CreateUniqueName(path.name, str(path.parent))
            report = Path(parameters[2].valueAsText) / ("batch_report_" + uuid.uuid4().hex + ".csv")
            parameters[4].value = str(report)
            failures = automation.run_jobs(jobs, report, bool(parameters[3].value))
            if failures:
                raise DownloadError(f"{failures} download(s) failed. Review the batch report: {report}")
        safe_execute(run)


class ExportDownloadScript:
    updateParameters = normalize_automation_parameters

    def __init__(self):
        self.label = "5. Python - Export Download Script"
        self.description = "Click Run to save the Python script only. DEM files will be saved to the DEM download folder when you run that script later."
        self.canRunInBackground = False

    def getParameterInfo(self):
        parameters = automation_parameters()
        parameters[2].displayName = "DEM download folder (used when the script runs)"
        script = arcpy.Parameter(displayName="Save Python script as (.py)", name="out_script", datatype="DEFile",
                                 parameterType="Required", direction="Output")
        script.filter.list = ["py"]
        return parameters + [script]

    def execute(self, parameters, messages):
        def run():
            jobs = automation.make_jobs(parameters[0].values, parameters[1].value, parameters[2].valueAsText)
            parameters[4].value = automation.export_script(
                parameters[4].valueAsText, jobs, Path(ROOT) / "OpenTopography.pyt",
                arcpy.env.geographicTransformations or "", arcpy.env.overwriteOutput, bool(parameters[3].value))
            arcpy.AddMessage("Python script saved; no DEMs have been downloaded. Run the script with ArcGIS Pro Python to save DEMs in: "
                             + parameters[2].valueAsText + ". Save your API key with Manage API Key first.")
        safe_execute(run)
