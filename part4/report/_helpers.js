// Builds CareBridge_Final_Report.docx (docx-js). Run: node build_report.js
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun, AlignmentType,
  HeadingLevel, WidthType, ShadingType, BorderStyle, LevelFormat, PageOrientation, PageBreak,
  Footer, PageNumber, TableOfContents, ExternalHyperlink,
} = require("docx");

const ROOT = path.join(__dirname, "..");
const NAVY = "14213D", GREY = "556070", LINE = "B7C0CC", HEAD_FILL = "E8EDF4";
const FONT = "Calibri";

// ---------- inline markup: **bold**, `code` ----------
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true, ...base }));
    else out.push(new TextRun({ text: t.slice(1, -1), font: "Consolas", size: (base.size || 22) - 2, ...base, }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}
const P = (t, opts = {}) => new Paragraph({ children: runs(t, opts.run || {}), spacing: { after: 120 }, ...opts.para });
const H1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const H3 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] });
const B = (t, level = 0) => new Paragraph({ numbering: { reference: "bullets", level }, children: runs(t), spacing: { after: 60 } });
let numInst = 0;
const NL = () => { numInst += 1; return []; };
const N = (t) => new Paragraph({ numbering: { reference: "numbers", level: 0, instance: numInst }, children: runs(t), spacing: { after: 60 } });
const Caption = (t) => new Paragraph({ children: [new TextRun({ text: t, italics: true, size: 19, color: GREY })], spacing: { before: 60, after: 200 } });
const Break = () => new Paragraph({ children: [new PageBreak()] });

function Code(lines) {
  return lines.map((l, i) => new Paragraph({
    children: [new TextRun({ text: l === "" ? " " : l, font: "Consolas", size: 17 })],
    shading: { type: ShadingType.CLEAR, fill: "F3F5F8", color: "auto" },
    spacing: { after: 0, line: 240 }, indent: { left: 120, right: 120 },
    ...(i === lines.length - 1 ? { spacing: { after: 160 } } : {}),
  }));
}

const border = { style: BorderStyle.SINGLE, size: 4, color: LINE };
const borders = { top: border, bottom: border, left: border, right: border };
function Tbl(headers, rows, widths, opts = {}) {
  const noHead = headers === null;
  const total = widths.reduce((a, b) => a + b, 0);
  const size = opts.size || 18;
  const cell = (t, w, head, fill) => new TableCell({
    width: { size: w, type: WidthType.DXA }, borders,
    shading: head ? { type: ShadingType.CLEAR, fill: HEAD_FILL, color: "auto" } : (fill ? { type: ShadingType.CLEAR, fill, color: "auto" } : undefined),
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: String(t).split("\n").map((line) => new Paragraph({ children: runs(line, { size, bold: head || undefined }), spacing: { after: 0 } })),
  });
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [
      ...(noHead ? [] : [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, widths[i], true)) })]),
      ...rows.map((r) => new TableRow({ children: r.map((c, i) => cell(c, widths[i], !!(opts.firstColFill && i === 0), opts.fill && opts.fill(r))) })),
    ],
  });
}
const Gap = () => new Paragraph({ children: [], spacing: { after: 120 } });

function Img(file, wPx, hPx, widthIn) {
  const w = widthIn * 96, h = w * hPx / wPx;
  return new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 0 }, keepNext: true,
    children: [new ImageRun({ type: "png", data: fs.readFileSync(path.join(ROOT, file)), transformation: { width: w, height: h } })] });
}
function Note(t) {
  return new Table({ width: { size: 10080, type: WidthType.DXA }, columnWidths: [10080], rows: [new TableRow({ children: [
    new TableCell({ width: { size: 10080, type: WidthType.DXA }, borders: { top: border, bottom: border, left: { style: BorderStyle.SINGLE, size: 24, color: NAVY }, right: border },
      shading: { type: ShadingType.CLEAR, fill: "F3F5F8", color: "auto" }, margins: { top: 90, bottom: 90, left: 160, right: 160 },
      children: [new Paragraph({ children: runs(t, { size: 20 }), spacing: { after: 0 } })] })] })] });
}
function Todo(t) {
  return new Table({ width: { size: 10080, type: WidthType.DXA }, columnWidths: [10080], rows: [new TableRow({ children: [
    new TableCell({ width: { size: 10080, type: WidthType.DXA }, borders,
      shading: { type: ShadingType.CLEAR, fill: "FFF4C2", color: "auto" }, margins: { top: 90, bottom: 90, left: 160, right: 160 },
      children: [new Paragraph({ children: runs(t, { size: 20 }), spacing: { after: 0 } })] })] })] });
}
const Link = (text, url) => new ExternalHyperlink({ link: url, children: [new TextRun({ text, style: "Hyperlink", size: 19 })] });
const Ref = (n, label, url) => new Paragraph({ spacing: { after: 60 }, children: [new TextRun({ text: `[${n}] ${label}. `, size: 19 }), Link(url, url)] });


