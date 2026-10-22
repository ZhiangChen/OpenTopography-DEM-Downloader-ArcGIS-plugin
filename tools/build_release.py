"""Generate ArcGIS tool metadata and package an explicit allowlist of source files."""
from pathlib import Path
import sys
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from otdem import __version__
from help_content import TOOLS, TOOLBOX_SUMMARY


def metadata(name, title, summary, usage, parameters, example):
    root = ET.Element("metadata", {"xml:lang": "en"})
    ET.SubElement(ET.SubElement(root, "Esri"), "ArcGISFormat").text = "1.0"
    tool = ET.SubElement(root, "tool", {"name": name, "displayname": title, "toolboxalias": "otdem"})
    ET.SubElement(tool, "summary").text = summary
    ET.SubElement(tool, "usage").text = usage
    params = ET.SubElement(tool, "parameters")
    for param_name, label, dialog, python, direction, datatype, required in parameters:
        parameter = ET.SubElement(params, "param", {"name": param_name, "displayname": label,
                                  "direction": direction, "datatype": datatype, "type": required})
        ET.SubElement(parameter, "dialogReference").text = dialog
        ET.SubElement(parameter, "pythonReference").text = python
    sample = ET.SubElement(ET.SubElement(tool, "scriptExamples"), "scriptExample")
    for tag, text in zip(("title", "para", "code"), example):
        ET.SubElement(sample, tag).text = text
    data = ET.SubElement(root, "dataIdInfo")
    ET.SubElement(ET.SubElement(data, "idCitation"), "resTitle").text = title
    ET.SubElement(data, "idAbs").text = summary
    ET.indent(root)
    ET.ElementTree(root).write(ROOT / f"OpenTopography.{name}.pyt.xml", encoding="utf-8", xml_declaration=True)


def main():
    for name, content in TOOLS.items():
        metadata(name, **content)
    root = ET.Element("metadata", {"xml:lang": "en"})
    ET.SubElement(root, "toolbox", {"name": "OpenTopography", "alias": "otdem"})
    data = ET.SubElement(root, "dataIdInfo")
    ET.SubElement(ET.SubElement(data, "idCitation"), "resTitle").text = "OpenTopography DEM Downloader"
    ET.SubElement(data, "idAbs").text = TOOLBOX_SUMMARY
    ET.indent(root)
    ET.ElementTree(root).write(ROOT / "OpenTopography.pyt.xml", encoding="utf-8", xml_declaration=True)
    files = [ROOT / name for name in ["OpenTopography.pyt", "manage_key.pyw", "README.md", "NOTICE.md", "LICENSE", "VALIDATION.md", ".gitignore"]]
    for folder, pattern in [("otdem", "*.py"), ("tests", "*.py"), ("tools", "*.py"), ("licenses", "*.txt")]:
        files.extend((ROOT / folder).glob(pattern))
    files.extend(ROOT.glob("*.pyt.xml"))
    destination = ROOT / "dist" / f"OpenTopography-ArcGIS-{__version__}.zip"
    destination.parent.mkdir(exist_ok=True)
    with ZipFile(destination, "w", ZIP_DEFLATED) as archive:
        for file in sorted(files):
            archive.write(file, "OpenTopography/" + file.relative_to(ROOT).as_posix())
    print(destination)


if __name__ == "__main__":
    main()
