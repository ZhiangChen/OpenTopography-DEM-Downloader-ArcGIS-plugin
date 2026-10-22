"""Product routing adapted from the QGIS plugin (see NOTICE.md)."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Dataset:
    code: str
    label: str
    footprint_id: str
    endpoint: str = "globaldem"
    parameter: str = "demtype"
    area_limit_km2: int | None = None

    @property
    def coverage_url(self):
        return ("https://portal.opentopography.org/getGeoJson?host=OT&id="
                + self.footprint_id + "&isRaster=true")


DATASETS = (
    Dataset("ANADEM", "Agência Nacional de Águas DEM (ANADEM) 30m", "OTSDEM.082025.4674.1"),
    Dataset("AW3D30", "ALOS World 3D 30m", "OTALOS.112016.4326.2"),
    Dataset("AW3D30_E", "ALOS World 3D Ellipsoidal 30m", "OTALOS.082017.4326.1"),
    Dataset("COP30", "Copernicus Global DSM 30m", "OTSDEM.032021.4326.3"),
    Dataset("COP90", "Copernicus Global DSM 90m", "OTSDEM.032021.4326.1"),
    Dataset("EU_DTM", "EU DTM 30m", "OTSDEM.092022.3035.1"),
    Dataset("GEBCOIceTopo", "GEBCOIceTopo Bathymetry 500m", "OTSDEM.122023.4326.1"),
    Dataset("GEBCOSubIceTopo", "GEBCOSubIceTopo Bathymetry 500m", "OTSDEM.122023.4326.2"),
    Dataset("GEDI_L3", "GEDI L3 1km", "OTSDEM.032022.4326.1"),
    Dataset("SRTM15Plus", "Global Bathymetry SRTM15+ V2.55 500m", "OTSRTM.122019.4326.1"),
    Dataset("GEDTM30", "Global Ensemble Digital Terrain Model 30m", "OTSDEM.082025.4326.1"),
    Dataset("NASADEM", "NASADEM Global DEM 30m", "OTSDEM.032021.4326.2"),
    Dataset("SRTMGL1", "SRTM 30m", "OTSRTM.082015.4326.1"),
    Dataset("SRTMGL3", "SRTM 90m", "OTSRTM.042013.4326.1"),
    Dataset("SRTMGL1_E", "SRTM GL1 Ellipsoidal 30m", "OTSRTM.082016.4326.1"),
    Dataset("USGS30m", "USGS 3DEP 1 arc-second DEM (~30 m)", "OTNED.012021.4269.2", "usgsdem", "datasetName", 225000),
    Dataset("USGS10m", "USGS 3DEP 1/3 arc-second DEM (~10 m)", "OTNED.012021.4269.1", "usgsdem", "datasetName", 25000),
    Dataset("USGS1m", "USGS 3DEP 1 meter DEM", "OTNED.012021.4269.3", "usgsdem", "datasetName", 250),
)
BY_CODE = {item.code: item for item in DATASETS}
BY_LABEL = {item.label: item for item in DATASETS}


def get_dataset(code):
    """Resolve QGIS display names or legacy API codes used by scripts."""
    try:
        return BY_CODE[code] if code in BY_CODE else BY_LABEL[code]
    except (KeyError, TypeError):
        raise ValueError("Select a valid DEM dataset.") from None
