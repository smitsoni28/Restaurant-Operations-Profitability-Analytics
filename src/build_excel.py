from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.data_source import AxDataSource, StrRef
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.worksheet import Worksheet
from psycopg import Connection

from src.config import BRANCHES, YEAR
from src.excel_output import branch_pivot, recalculate

MONEY = '"€"#,##0.00;[Red]("€"#,##0.00);"-"'
PERCENT, UNITS = "0.0%", '#,##0;[Red](#,##0);"-"'


def add_table(sheet: Worksheet, name: str, column: int, labels: tuple[str, ...],
              rows: list[tuple]) -> None:
    for row_index, row in enumerate([labels, *rows], 1):
        for col_index, value in enumerate(row, column):
            sheet.cell(row_index, col_index, value)
    first, last = (get_column_letter(i) for i in (column, column + len(labels) - 1))
    table = Table(displayName=name, ref=f"{first}1:{last}{len(rows) + 1}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    sheet.add_table(table)


def build_excel(conn: Connection, target: Path) -> None:
    category = conn.execute("""
        SELECT branch, month, category, SUM(quantity), SUM(revenue), SUM(food_cost), SUM(other_cost)
        FROM v_sales_lines GROUP BY branch, month, category ORDER BY branch, month, category
    """).fetchall()
    branch_month = conn.execute("""
        SELECT branch, EXTRACT(MONTH FROM date)::int AS month, SUM(orders), SUM(revenue),
               SUM(food_cost), SUM(other_cost), SUM(labour_hours), SUM(labour_cost),
               SUM(waste_cost), SUM(contribution)
        FROM v_hourly GROUP BY branch, month ORDER BY branch, month
    """).fetchall()
    products = conn.execute("""
        SELECT product, category, SUM(quantity), SUM(revenue), SUM(food_cost), SUM(other_cost),
               SUM(revenue - food_cost - other_cost) / NULLIF(SUM(revenue), 0)
        FROM v_sales_lines GROUP BY product, category ORDER BY product
    """).fetchall()

    book = Workbook()
    book.remove(book.active)
    sheets = {name: book.create_sheet(name) for name in (
        "README", "Data", "ProductList", "ProductData", "Lookup", "Branch_Comparison", "Monthly", "Charts", "Pivot",
        "Scenario",
    )}
    intro = sheets["README"]
    for row in [
        (f"Restaurant operations | {YEAR}",),
        ("SYNTHETIC DATA · EUR",),
        ("Filter CategoryMonth for menu mix. Use BranchMonth for labour, waste and contribution.",),
        ("Branch_Comparison summarizes sales. Monthly compares the 12 months within each branch.",),
        ("Choose a product on Lookup to inspect its sales and product margin.",),
        ("Contribution deducts food, other costs, labour and waste. Overheads are excluded.",),
        ("Product margin deducts food and other costs from revenue, then divides by revenue.",),
    ]:
        intro.append(row)
    data = sheets["Data"]
    add_table(data, "CategoryMonth", 1, ("Branch", "Month", "Category", "Units", "Revenue", "Food Cost", "Other Cost"),
              category)
    branch_labels = ("Branch", "Month", "Orders", "Revenue", "Food Cost", "Other Cost",
                     "Labour Hours", "Labour Cost", "Waste Cost", "Contribution")
    add_table(data, "BranchMonth", 9, branch_labels, branch_month)
    for row in range(2, len(category) + 2):
        formats(data, row, "E:G", MONEY)
        formats(data, row, "D:D", UNITS)
    for row in range(2, len(branch_month) + 2):
        for columns, number_format in (("L:N", MONEY), ("P:R", MONEY), ("K:K", UNITS), ("O:O", UNITS)):
            formats(data, row, columns, number_format)

    product_list, product_data = sheets["ProductList"], sheets["ProductData"]
    product_list.append(("Product",))
    for product, *_ in products:
        product_list.append((product,))
    add_table(product_data, "ProductTotals", 1,
              ("Product", "Category", "Units", "Revenue", "Food Cost", "Other Cost", "Product Margin"), products)
    for row in range(2, len(products) + 2):
        formats(product_data, row, "C:C", UNITS)
        formats(product_data, row, "D:F", MONEY)
        formats(product_data, row, "G:G", PERCENT)
    book.defined_names.add(DefinedName("ProductNames", attr_text=f"'ProductList'!$A$2:$A${len(products) + 1}"))
    lookup = sheets["Lookup"]
    lookup.append(("Product", products[0][0]))
    picker = DataValidation(type="list", formula1="ProductNames", allow_blank=False, showErrorMessage=True)
    picker.errorTitle, picker.error = "Unknown product", "Choose a product from the list."
    lookup.add_data_validation(picker)
    picker.add(lookup["B1"])
    for column in ("Category", "Units", "Revenue", "Food Cost", "Other Cost", "Product Margin"):
        lookup.append((column, f'=IFERROR(INDEX(ProductTotals[{column}],MATCH($B$1,ProductTotals[Product],0)),"")'))
    lookup["B3"].number_format = UNITS
    lookup["B7"].number_format = PERCENT
    for row in range(4, 7):
        lookup[f"B{row}"].number_format = MONEY

    comparison = sheets["Branch_Comparison"]
    comparison.append(("Branch", "Revenue", "Orders", "Avg Order Value", "Food Cost", "Food %"))
    for row, branch in enumerate(BRANCHES, 2):
        comparison.append((branch, *(
            f"=SUMIFS(BranchMonth[{metric}],BranchMonth[Branch],$A{row})"
            for metric in ("Revenue", "Orders")
        ), f'=IF(C{row}=0,"",B{row}/C{row})',
            f"=SUMIFS(BranchMonth[Food Cost],BranchMonth[Branch],$A{row})", f'=IF(B{row}=0,"",E{row}/B{row})'))
        for columns, number_format in (("B:B", MONEY), ("C:C", UNITS), ("D:E", MONEY), ("F:F", PERCENT)):
            formats(comparison, row, columns, number_format)

    monthly = sheets["Monthly"]
    monthly.append(("Month", *(f"Branch {branch}" for branch in BRANCHES)))
    for month in range(1, 13):
        row = month + 1
        monthly.append((month, *(
            f'=SUMIFS(BranchMonth[Revenue],BranchMonth[Month],$A{row},BranchMonth[Branch],"{branch}")'
            for branch in BRANCHES
        )))
        formats(monthly, row, "B:D", MONEY)
    make_charts(sheets["Charts"], comparison, monthly)
    pivot = sheets["Pivot"]
    branch_pivot(pivot, branch_labels, branch_month)
    for row in range(2, pivot.max_row + 1):
        pivot[f"B{row}"].number_format = MONEY
    add_scenario(sheets["Scenario"])

    for sheet in sheets.values():
        style(sheet)
    intro.column_dimensions["A"].width = 88
    for cell in intro["A"]:
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        intro.row_dimensions[cell.row].height = 30
    scenario = sheets["Scenario"]
    scenario.merge_cells("A15:D15")
    scenario["A15"].alignment = Alignment(wrap_text=True, vertical="center")
    scenario.row_dimensions[15].height = 32
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as work:
        source = Path(work) / target.name
        book.save(source)
        recalculate(source, target)


def add_scenario(sheet: Worksheet) -> None:
    sheet.append(("Change assumption", "Input", "Baseline EUR", "Scenario EUR"))
    for label in ("Net price", "Volume", "Food cost per unit", "Hourly wage"):
        sheet.append((label, 0))
    for row in range(2, 6):
        sheet[f"B{row}"].number_format = PERCENT
        sheet[f"B{row}"].fill = PatternFill("solid", fgColor="DCEEFF")
    sheet.append(())
    for label, field, formula in (
        ("Revenue", "Revenue", "=C7*(1+B2)*(1+B3)"),
        ("Food cost", "Food Cost", "=C8*(1+B3)*(1+B4)"),
        ("Other cost", "Other Cost", "=IF(C7=0,0,D7*C9/C7)"),
        ("Labour cost", "Labour Cost", "=C10*(1+B5)"),
        ("Waste cost", "Waste Cost", "=C11"),
        ("Contribution", "Contribution", "=D7-SUM(D8:D11)"),
    ):
        sheet.append((label, None, f"=SUM(BranchMonth[{field}])", formula))
        formats(sheet, sheet.max_row, "C:D", MONEY)
    sheet["A15"] = ("Demand response is an assumption. Enter volume separately from price. "
                    "Staffed hours and waste are held constant.")


def formats(sheet: Worksheet, row: int, columns: str, number_format: str) -> None:
    first, last = columns.split(":")
    for cell in sheet[f"{first}{row}:{last}{row}"][0]:
        cell.number_format = number_format


def style(sheet: Worksheet) -> None:
    sheet.sheet_view.showGridLines = False
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.freeze_panes = "B2" if sheet.title in {"Data", "ProductData", "Monthly", "Branch_Comparison"} else None
    for column in sheet.columns:
        if all(cell.value is None for cell in column):
            continue
        width = max((len(str(cell.value)) for cell in column if cell.value is not None and cell.data_type != "f"),
                    default=0)
        sheet.column_dimensions[column[0].column_letter].width = min(max(width + 4, 15), 42)
        for cell in column:
            header = cell.row == 1
            cell.font = Font(name="Helvetica Neue", size=14 if header and sheet.title == "README" else 10,
                             bold=header, color="FFFFFF" if header else "203247")
            if header:
                cell.fill = PatternFill("solid", fgColor="17365D")
    sheet.row_dimensions[1].height = 23


def make_charts(sheet: Worksheet, comparison: Worksheet, monthly: Worksheet) -> None:
    bar = BarChart()
    bar.title, bar.y_axis.title, bar.x_axis.title = "Revenue by branch", "EUR", "Branch"
    bar.add_data(Reference(comparison, min_col=2, min_row=1, max_row=4), titles_from_data=True)
    labels = Reference(comparison, min_col=1, min_row=2, max_row=4)
    bar.series[0].cat = AxDataSource(strRef=StrRef(f=str(labels)))
    bar.legend = None
    bar.style, bar.width, bar.height = 10, 23, 11
    sheet.add_chart(bar, "A2")
    line = LineChart()
    line.title, line.y_axis.title, line.x_axis.title = "Monthly revenue by branch", "EUR", "Month"
    line.add_data(Reference(monthly, min_col=2, max_col=4, min_row=1, max_row=13), titles_from_data=True)
    line.set_categories(Reference(monthly, min_col=1, min_row=2, max_row=13))
    line.legend.position = "b"
    line.style, line.width, line.height = 13, 23, 11
    sheet.add_chart(line, "A25")
