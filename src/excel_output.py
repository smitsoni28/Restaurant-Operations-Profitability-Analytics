import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.pivot import cache, record, table
from openpyxl.worksheet.worksheet import Worksheet

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def branch_pivot(sheet: Worksheet, labels: tuple[str, ...], rows: list[tuple]) -> None:
    branches = sorted({row[0] for row in rows})
    revenue = labels.index("Revenue")
    fields = [cache.CacheField(name=labels[0], sharedItems=cache.SharedItems(
        _fields=[cache.Text(v=branch) for branch in branches]))]
    fields.extend(cache.CacheField(name=label, sharedItems=cache.SharedItems(
        containsNumber=True, containsSemiMixedTypes=False, containsString=False)) for label in labels[1:])
    source = cache.CacheSource(type="worksheet", worksheetSource=cache.WorksheetSource(
        sheet="Data", ref=f"I1:R{len(rows) + 1}"))
    pivot_cache = cache.CacheDefinition(cacheSource=source, cacheFields=fields,
                                        recordCount=len(rows), saveData=True)
    pivot_cache.records = record.RecordList(r=[
        record.Record(_fields=[record.Index(v=branches.index(row[0])),
                               *(record.Number(v=float(value)) for value in row[1:])]) for row in rows
    ])
    fields = [table.PivotField(axis="axisRow", showAll=False, defaultSubtotal=False,
                              items=[table.FieldItem(x=i) for i in range(len(branches))])]
    fields.extend(table.PivotField(dataField=(i == revenue), showAll=False) for i in range(1, len(labels)))
    pivot = table.TableDefinition(
        name="RevenueByBranch", cacheId=1, dataCaption="Values",
        location=table.Location(ref=f"A1:B{len(branches) + 2}", firstHeaderRow=1,
                                firstDataRow=1, firstDataCol=1),
        pivotFields=fields, rowFields=[table.RowColField(x=0)],
        rowItems=[*(table.RowColItem(x=[table.Index(v=i)]) for i in range(len(branches))),
                  table.RowColItem(t="grand", x=[table.Index()])],
        colItems=[table.RowColItem(x=[table.Index()])],
        dataFields=[table.DataField(name="Sum of Revenue", fld=revenue)],
        pivotTableStyleInfo=table.PivotTableStyle(name="PivotStyleMedium2", showRowHeaders=True),
    )
    pivot.cache = pivot_cache
    sheet.add_pivot(pivot)
    sheet.append(("Branch", "Sum of Revenue"))
    for branch in branches:
        sheet.append((branch, sum(row[revenue] for row in rows if row[0] == branch)))
    sheet.append(("Grand Total", sum(row[revenue] for row in rows)))


def recalculate(source: Path, target: Path) -> None:
    with TemporaryDirectory() as work:
        directory = Path(work)
        result = subprocess.run(
            ["soffice", f"-env:UserInstallation={(directory / 'profile').as_uri()}", "--headless",
             "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", work, str(source)],
            capture_output=True, text=True, timeout=120,
        )
        output = directory / source.name
        if result.returncode or not output.is_file():
            raise RuntimeError(f"LibreOffice recalculation failed. {result.stderr.strip() or result.stdout.strip()}")
        calculated = load_workbook(output, data_only=True)
        try:
            if not calculated["Pivot"]._pivots:
                raise RuntimeError("LibreOffice did not import the PivotTable")
            # Transfer calculated values while preserving Excel tables, charts and pivot definitions.
            inject_values(source, target, calculated)
        finally:
            calculated.close()


def inject_values(source: Path, target: Path, calculated) -> None:
    ET.register_namespace("", NS)
    ET.register_namespace("r", "http://schemas.openxmlformats.org/officeDocument/2006/relationships")
    updated = target.with_suffix(".tmp")
    with ZipFile(source) as incoming, ZipFile(updated, "w") as outgoing:
        worksheets = {f"xl/worksheets/sheet{i}.xml": sheet for i, sheet in enumerate(calculated.worksheets, 1)}
        for part in incoming.infolist():
            content = incoming.read(part)
            if part.filename in worksheets:
                sheet = worksheets[part.filename]
                xml = ET.fromstring(content)
                for cell in xml.iter(f"{{{NS}}}c"):
                    if cell.find(f"{{{NS}}}f") is None:
                        continue
                    cached = sheet[cell.attrib["r"]]
                    value = cached.value
                    if cached.data_type == "e" or value is None:
                        raise RuntimeError(f"Invalid calculated formula in {sheet.title}!{cached.coordinate}")
                    node = cell.find(f"{{{NS}}}v")
                    if node is None:
                        node = ET.SubElement(cell, f"{{{NS}}}v")
                    cell.set("t", "str" if isinstance(value, str) else "n")
                    node.text = str(value)
                content = ET.tostring(xml, encoding="utf-8")
            outgoing.writestr(part, content)
    updated.replace(target)
