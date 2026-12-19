"""Concise plain-text help for ArcGIS tool and parameter info icons."""

TOOLS = {'DownloadDEM': {'title': '3. Download - Download DEM',
                 'summary': 'Download an OpenTopography DEM as a GeoTIFF. Save your key with Manage API Key '
                            'before running.',
                 'usage': 'Choose a dataset, define an extent with a known coordinate system, and save to a '
                          'disk folder. For failed downloads, check your key and dataset access or try a '
                          'smaller area. Transformations are automatic; override using Environments > '
                          'Geographic Transformations > Select Transformation. WGS84 extents need none.',
                 'parameters': [('dataset',
                                 'DEM dataset',
                                 'Choose the DEM product. Default: Copernicus Global DSM 30m. USGS products '
                                 'require appropriate API-key access.',
                                 "Full dataset name or API code, such as 'COP30' or 'USGS10m'.",
                                 'Input',
                                 'String',
                                 'Required'),
                                ('extent',
                                 'Download extent (with coordinate system)',
                                 'Select an area from the map, a layer, a drawn rectangle, or entered '
                                 'coordinates. A known coordinate system is required. Split areas crossing '
                                 'the antimeridian.',
                                 'Pass an arcpy.Extent with spatial_reference set.',
                                 'Input',
                                 'Extent',
                                 'Required'),
                                ('out_raster',
                                 'Output GeoTIFF',
                                 'Choose a .tif or .tiff path in an existing disk folder, or select memory '
                                 'for a temporary GeoTIFF on disk. Geodatabase outputs are unsupported. '
                                 'Export temporary rasters to keep them.',
                                 'Full GeoTIFF path, or memory/in_memory for temporary disk storage. '
                                 'Returns the actual file path as result[0]. Replacement follows arcpy.env.overwriteOutput.',
                                 'Output',
                                 'Raster Dataset',
                                 'Optional'),
                                ('out_coordinate_system',
                                 'Output Coordinate System',
                                 'Leave blank to keep the original GeoTIFF. Select a horizontal coordinate system '
                                 'to project the DEM locally with bilinear resampling. Elevation units stay unchanged.',
                                 'Optional arcpy.SpatialReference, such as arcpy.SpatialReference(32612).',
                                 'Input',
                                 'Coordinate System',
                                 'Optional')],
                 'example': ('Download a small DEM',
                             'Run after saving a key with Manage API Key. Create C:\\Data first; adjust the '
                             'toolbox path.',
                             'import arcpy\n'
                             'arcpy.ImportToolbox(r"C:\\Tools\\OpenTopography\\OpenTopography.pyt")\n'
                             'extent = arcpy.Extent(-111.96, 33.42, -111.95, 33.43,\n'
                             '                      spatial_reference=arcpy.SpatialReference(4326))\n'
                             'result = arcpy.otdem.DownloadDEM("COP30", extent, r"C:\\Data\\dem.tif")\n'
                             'print(result[0])')},
 'ShowDatasetCoverage': {'title': '2. Coverage - Show Dataset Coverage',
                         'summary': 'Preview a dataset footprint using temporary storage. No save path or '
                                    'API key is required. Coverage does not guarantee data availability.',
                         'usage': 'Choose a dataset and click Run. Enable Refresh to fetch a new footprint. '
                                  'To keep the coverage permanently, use Data > Export Features on the layer '
                                  'and save it to your own geodatabase.',
                         'parameters': [('dataset',
                                         'DEM dataset',
                                         'Choose the dataset whose footprint you want to preview. This '
                                         'displays coverage only; use Download DEM for elevation data.',
                                         "Full dataset name or API code, such as 'COP30' or 'USGS10m'.",
                                         'Input',
                                         'String',
                                         'Required'),
                                        ('refresh',
                                         'Refresh saved footprint',
                                         'Unchecked: reuse the temporary footprint for this dataset. '
                                         'Checked: fetch a new copy. No overwrite setting is needed.',
                                         'Default False. Pass True to fetch a new temporary footprint.',
                                         'Input',
                                         'Boolean',
                                         'Optional'),
                                        ('out_coverage',
                                         'Output coverage',
                                         'Temporary coverage feature class, filled automatically. Export the '
                                         'layer to a permanent geodatabase if you need to keep it.',
                                         'Derived temporary feature class, returned as result[0]. Copy it to '
                                         'permanent storage if needed.',
                                         'Output',
                                         'Feature Class',
                                         'Derived')],
                         'example': ('Preview temporary coverage',
                                     'No API key or output path required. Adjust the toolbox path.',
                                     'import arcpy\n'
                                     'arcpy.ImportToolbox(r"C:\\Tools\\OpenTopography\\OpenTopography.pyt")\n'
                                     'result = arcpy.otdem.ShowDatasetCoverage("USGS10m")\n'
                                     'print(result[0])\n'
                                     '# Fetch a fresh temporary copy:\n'
                                     'arcpy.otdem.ShowDatasetCoverage("USGS10m", True)')},
 'ManageAPIKey': {'title': '1. Setup - Manage API Key',
                  'summary': 'Click Run to open the API key window. Save, replace, or remove your '
                             'OpenTopography API key there.',
                  'usage': 'Click Run to open the key window. Paste your key, select Save / replace key, and '
                           'confirm the saved status before downloading. Saving does not verify dataset '
                           'access. Use Get an OpenTopography API key in the window if you need a key.',
                  'parameters': [],
                  'example': ('Open the credential window interactively',
                              'Run in a signed-in desktop session. Save the key in the window before '
                              'starting downloads; never pass a key to this tool.',
                              'import arcpy\n'
                              'arcpy.ImportToolbox(r"C:\\Tools\\OpenTopography\\OpenTopography.pyt")\n'
                              'arcpy.otdem.ManageAPIKey()')}}

_automation_parameters = [
    ('datasets', 'DEM datasets', 'Select one or more DEM products to download.',
     'List of full dataset names or API codes.', 'Input', 'String', 'Required'),
    ('extent', 'Download extent (with coordinate system)',
     'Choose one area for all selected datasets. Its coordinate system must be known.',
     'An arcpy.Extent with spatial_reference set.', 'Input', 'Extent', 'Required'),
    ('output_folder', 'Output folder', 'Choose an existing folder for downloaded GeoTIFFs.',
     'Absolute path to an existing disk folder.', 'Input', 'Folder', 'Required'),
    ('continue_on_error', 'Continue after a failed download',
     'Continue with remaining datasets after a failure. Cancellation always stops the batch.',
     'True by default. False skips remaining jobs after the first failure.', 'Input', 'Boolean', 'Optional')]

TOOLS['BatchDownloadDEM'] = {
    'title': '4. Batch - Batch Download DEM',
    'summary': 'Download several DEM datasets for one extent and save a CSV results report.',
    'usage': 'Save a key with Manage API Key first. Outputs use unique filenames. '
             'Review the report for successes, failures and skipped jobs. '
             'Use Environments > Geographic Transformations to override automatic selection.',
    'parameters': _automation_parameters + [
        ('report', 'Batch report', 'CSV report with each dataset, output path, status and message.',
         'Derived CSV path, returned as result[0].', 'Output', 'File', 'Derived')],
    'example': ('Download multiple datasets', 'Import the toolbox and define an extent first.',
                'result = arcpy.otdem.BatchDownloadDEM(["COP30", "COP90"], extent, r"C:\\Data", True)\n'
                'print(result[0])')}

TOOLS['ExportDownloadScript'] = {
    'title': '5. Python - Export Download Script',
    'summary': 'Click Run to save the Python script only. DEM files are downloaded when you run the saved script later.',
    'usage': 'Choose the future DEM download folder and a separate .py file path for the script. '
             'Run the saved .py file using licensed ArcGIS Pro Python under the account with the saved key. '
             'Keep the plugin installed. The script captures transformation and overwrite settings. '
             'Edit JOBS to use different extents or output paths. Enable Overwrite Outputs to replace an existing script.',
    'parameters': _automation_parameters[:2] + [
        ('output_folder', 'DEM download folder (used when the script runs)',
         'Choose an existing folder where the script will save DEM GeoTIFFs when run later. Exporting the script does not download DEMs.',
         'Absolute destination folder recorded in the generated download jobs.', 'Input', 'Folder', 'Required'),
        _automation_parameters[3],
        ('out_script', 'Save Python script as (.py)',
         'Choose the full path and filename for the Python script saved now, for example C:\\Data\\download_dem.py. This can be separate from the DEM download folder.',
         'Absolute .py path. Replacement follows arcpy.env.overwriteOutput.', 'Output', 'File', 'Required')],
    'example': ('Export a download script', 'Import the toolbox and define an extent first.',
                'arcpy.otdem.ExportDownloadScript(["COP30"], extent, r"C:\\Data", True, r"C:\\Data\\download.py")')}

TOOLBOX_SUMMARY = 'Download DEMs, run batches, export Python scripts, preview coverage, and manage your API key in ArcGIS Pro.'
