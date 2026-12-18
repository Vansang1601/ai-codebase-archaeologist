import fs from "node:fs/promises";
import { pathToFileURL } from "node:url";

const [runtime, source, target] = process.argv.slice(2);
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(runtime));
const rows = (await fs.readFile(source, "utf8")).trimEnd().split("\n").map(line => JSON.parse(line));
const fields = Object.keys(rows[0]);
const title = "Duyệt dữ liệu Archaeologist";
const workbook = Workbook.create();
const sheet = workbook.worksheets.add("Duyệt dữ liệu");
sheet.showGridLines = false;
sheet.getRange("A:A").format.columnWidth = 2.83203125;
sheet.getRange("A2").values = [["x"]];
sheet.getRange("B2").values = [[title]];
sheet.getRange("B2").format.font = { name: "Helvetica Neue", size: 14, bold: true, color: "#233B50" };
sheet.getRange("B3").values = [["Duyệt dữ liệu"]];
sheet.getRange("B2:P2").format.borders = { bottom: { style: "thin", color: "#D4E1EA" } };
const grid = [fields, ...rows.map(row => fields.map(key => row[key]))];
if (grid.some(row => row.some(value => typeof value === "string" && value.length > 32767))) {
  throw new Error("Excel text limit exceeded. Preserve the record in HTML and add a continuation column.");
}
const range = sheet.getRangeByIndexes(4, 1, grid.length, fields.length);
range.values = grid;
range.format.font = { name: "Helvetica Neue", size: 10, color: "#233B50" };
range.format.rowHeight = 30;
range.format.wrapText = true;
const table = sheet.tables.add(range.address.split("!").at(-1), true, "DatasetReview");
table.style = "TableStyleMedium2";
table.showFilterButton = true;
sheet.getRange("B5:P5").format.rowHeight = 29;
sheet.getRange("B5:P5").format.horizontalAlignment = "center";
sheet.freezePanes.freezeRows(5);
const widths = [26, 24, 16, 38, 13, 24, 26, 30, 53, 50, 58, 43, 70, 17, 30];
widths.forEach((width, i) => {
  sheet.getRangeByIndexes(4, i + 1, 1, 1).format.columnWidth = width;
});
workbook.recalculate();
const view = await workbook.render({ sheetName: sheet.name, range: "A1:H12", scale: 1 });
await fs.writeFile(source + ".png", new Uint8Array(await view.arrayBuffer()));
const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(target);
