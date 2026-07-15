"""Convert the Wazuh AI Markdown report to a formatted Word document."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Iterable

from docx import Document
from docx.document import Document as DocumentObject
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


SOURCE = Path("docs/BAO_CAO_THUC_NGHIEM_WAZUH_AI.md")
OUTPUT = Path("docs/BAO_CAO_THUC_NGHIEM_WAZUH_AI.docx")
FONT_NAME = "Times New Roman"
INK = "172033"
BLUE = "1D4ED8"
LIGHT_BLUE = "DBEAFE"
LIGHT_GRAY = "F1F5F9"
TABLE_BORDER = "94A3B8"


def _set_run_font(run: object, name: str, size: float | None = None) -> None:
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)


def _set_cell_shading(cell: object, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = properties.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        properties.append(shading)
    shading.set(qn("w:fill"), fill)


def _set_cell_margins(cell: object, top: int = 80, start: int = 100, bottom: int = 80, end: int = 100) -> None:
    properties = cell._tc.get_or_add_tcPr()
    margins = properties.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        properties.append(margins)
    for edge, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        element = margins.find(qn(f"w:{edge}"))
        if element is None:
            element = OxmlElement(f"w:{edge}")
            margins.append(element)
        element.set(qn("w:w"), str(value))
        element.set(qn("w:type"), "dxa")


def _set_table_borders(table: object) -> None:
    properties = table._tbl.tblPr
    borders = properties.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        properties.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = borders.find(qn(f"w:{edge}"))
        if element is None:
            element = OxmlElement(f"w:{edge}")
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), TABLE_BORDER)


def _add_hyperlink(paragraph: object, text: str, url: str) -> None:
    relationship_id = paragraph.part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)
    run = OxmlElement("w:r")
    properties = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), BLUE)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:ascii"), FONT_NAME)
    fonts.set(qn("w:hAnsi"), FONT_NAME)
    fonts.set(qn("w:eastAsia"), FONT_NAME)
    properties.extend((fonts, color, underline))
    run.append(properties)
    text_element = OxmlElement("w:t")
    text_element.text = text
    run.append(text_element)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


INLINE_PATTERN = re.compile(
    r"(\*\*[^*]+\*\*|`[^`]+`|\[[^]]+\]\([^)]+\))"
)


def _add_inline(paragraph: object, text: str) -> None:
    position = 0
    for match in INLINE_PATTERN.finditer(text):
        if match.start() > position:
            run = paragraph.add_run(text[position : match.start()])
            _set_run_font(run, FONT_NAME, 13)
        token = match.group(0)
        if token.startswith("**"):
            run = paragraph.add_run(token[2:-2])
            run.bold = True
            _set_run_font(run, FONT_NAME, 13)
        elif token.startswith("`"):
            run = paragraph.add_run(token[1:-1])
            run.font.color.rgb = RGBColor.from_string("9F1239")
            _set_run_font(run, "Consolas", 10.5)
        else:
            link = re.fullmatch(r"\[([^]]+)\]\(([^)]+)\)", token)
            if link:
                _add_hyperlink(paragraph, link.group(1), link.group(2))
        position = match.end()
    if position < len(text):
        run = paragraph.add_run(text[position:])
        _set_run_font(run, FONT_NAME, 13)


def _configure_document(document: DocumentObject) -> None:
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)
    section.left_margin = Cm(3)
    section.right_margin = Cm(2)
    section.header_distance = Cm(0.8)
    section.footer_distance = Cm(0.8)
    section.different_first_page_header_footer = True

    normal = document.styles["Normal"]
    normal.font.name = FONT_NAME
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
    normal.font.size = Pt(13)
    normal.font.color.rgb = RGBColor.from_string(INK)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    normal.paragraph_format.space_after = Pt(6)

    heading_specs = {
        "Heading 1": (16, BLUE, Pt(12), Pt(6), True),
        "Heading 2": (14, INK, Pt(10), Pt(4), False),
        "Heading 3": (13, INK, Pt(8), Pt(3), False),
    }
    for name, (size, color, before, after, page_break) in heading_specs.items():
        style = document.styles[name]
        style.font.name = FONT_NAME
        style._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = before
        style.paragraph_format.space_after = after
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.page_break_before = page_break

    if "Report Caption" not in document.styles:
        caption = document.styles.add_style("Report Caption", WD_STYLE_TYPE.PARAGRAPH)
    else:
        caption = document.styles["Report Caption"]
    caption.font.name = FONT_NAME
    caption._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
    caption.font.size = Pt(11)
    caption.font.italic = True
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(3)
    caption.paragraph_format.space_after = Pt(9)
    caption.paragraph_format.keep_together = True

    header = section.header
    paragraph = header.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("BÁO CÁO THỰC NGHIỆM WAZUH AI")
    run.font.color.rgb = RGBColor.from_string("64748B")
    _set_run_font(run, FONT_NAME, 9)

    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run("Trang ")
    _set_run_font(run, FONT_NAME, 10)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    paragraph._p.append(field)

    settings = document.settings._element
    update_fields = settings.find(qn("w:updateFields"))
    if update_fields is None:
        update_fields = OxmlElement("w:updateFields")
        settings.append(update_fields)
    update_fields.set(qn("w:val"), "true")


def _add_cover(document: DocumentObject, lines: list[str]) -> int:
    separator = lines.index("---")
    preamble = [line.strip() for line in lines[:separator] if line.strip()]
    title = preamble[0].removeprefix("# ")
    subtitle = preamble[1].removeprefix("## ")

    document.add_paragraph().paragraph_format.space_after = Pt(34)
    top = document.add_paragraph()
    top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = top.add_run("BÁO CÁO THỰC TẬP")
    run.bold = True
    run.font.color.rgb = RGBColor.from_string(BLUE)
    _set_run_font(run, FONT_NAME, 16)

    document.add_paragraph().paragraph_format.space_after = Pt(28)
    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = heading.add_run(title)
    run.bold = True
    _set_run_font(run, FONT_NAME, 24)

    subtitle_paragraph = document.add_paragraph()
    subtitle_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle_paragraph.add_run(subtitle)
    run.bold = True
    _set_run_font(run, FONT_NAME, 16)

    document.add_paragraph().paragraph_format.space_after = Pt(28)
    for line in preamble[2:]:
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.left_indent = Cm(1.2)
        paragraph.paragraph_format.right_indent = Cm(0.7)
        paragraph.paragraph_format.space_after = Pt(7)
        cleaned = line.rstrip("  ")
        _add_inline(paragraph, cleaned)

    document.add_paragraph().paragraph_format.space_after = Pt(28)
    location = document.add_paragraph()
    location.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = location.add_run("Ubuntu/WSL2 · 2026")
    _set_run_font(run, FONT_NAME, 12)
    location.add_run().add_break(WD_BREAK.PAGE)
    return separator + 1


def _add_toc(document: DocumentObject) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = ' TOC \\o "1-3" \\h \\z \\u '
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    message = OxmlElement("w:t")
    message.text = "Mục lục sẽ được cập nhật khi mở tài liệu trong Microsoft Word."
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend((begin, instruction, separate, message, end))


def _parse_table(lines: list[str], start: int) -> tuple[list[list[str]], int]:
    rows: list[list[str]] = []
    index = start
    while index < len(lines) and lines[index].strip().startswith("|"):
        cells = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
        rows.append(cells)
        index += 1
    if len(rows) >= 2 and all(re.fullmatch(r":?-{3,}:?", cell) for cell in rows[1]):
        rows.pop(1)
    return rows, index


def _add_table(document: DocumentObject, rows: list[list[str]]) -> None:
    if not rows:
        return
    columns = max(len(row) for row in rows)
    table = document.add_table(rows=len(rows), cols=columns)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    table.style = "Table Grid"
    _set_table_borders(table)
    for row_index, values in enumerate(rows):
        for column_index in range(columns):
            cell = table.cell(row_index, column_index)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            _set_cell_margins(cell)
            if row_index == 0:
                _set_cell_shading(cell, LIGHT_BLUE)
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.0
            _add_inline(paragraph, values[column_index] if column_index < len(values) else "")
            for run in paragraph.runs:
                _set_run_font(run, FONT_NAME, 9.5)
                if row_index == 0:
                    run.bold = True
    header_properties = table.rows[0]._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    header_properties.append(repeat)
    after = document.add_paragraph()
    after.paragraph_format.space_after = Pt(2)


def _add_image(document: DocumentObject, source_dir: Path, alt: str, target: str) -> None:
    path = (source_dir / target).resolve()
    if not path.exists():
        paragraph = document.add_paragraph()
        run = paragraph.add_run(f"[Thiếu hình: {alt} – {target}]")
        run.font.color.rgb = RGBColor.from_string("DC2626")
        return
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.keep_with_next = True
    run = paragraph.add_run()
    run.add_picture(str(path), width=Cm(15.2))


def _add_code(document: DocumentObject, lines: Iterable[str]) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.left_indent = Cm(0.5)
    paragraph.paragraph_format.right_indent = Cm(0.3)
    paragraph.paragraph_format.space_before = Pt(3)
    paragraph.paragraph_format.space_after = Pt(8)
    paragraph.paragraph_format.line_spacing = 1.0
    properties = paragraph._p.get_or_add_pPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), LIGHT_GRAY)
    properties.append(shading)
    run = paragraph.add_run("\n".join(lines))
    _set_run_font(run, "Consolas", 9)


def _add_rule(document: DocumentObject) -> None:
    paragraph = document.add_paragraph()
    properties = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "4")
    bottom.set(qn("w:color"), "CBD5E1")
    borders.append(bottom)
    properties.append(borders)
    paragraph.paragraph_format.space_after = Pt(6)


def _add_body(document: DocumentObject, source: Path, lines: list[str], start: int) -> None:
    index = start
    in_code = False
    code_lines: list[str] = []
    skip_manual_toc = False
    while index < len(lines):
        raw = lines[index].rstrip()
        stripped = raw.strip()

        if stripped.startswith("```"):
            if in_code:
                _add_code(document, code_lines)
                code_lines = []
                in_code = False
            else:
                in_code = True
            index += 1
            continue
        if in_code:
            code_lines.append(raw)
            index += 1
            continue

        if stripped == "## Mục lục":
            heading = document.add_paragraph("MỤC LỤC", style="Heading 1")
            heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _add_toc(document)
            skip_manual_toc = True
            index += 1
            continue
        if skip_manual_toc:
            if stripped == "---":
                skip_manual_toc = False
            index += 1
            continue

        if not stripped:
            index += 1
            continue
        if stripped == "---":
            _add_rule(document)
            index += 1
            continue

        image = re.fullmatch(r"!\[([^]]*)\]\(([^)]+)\)", stripped)
        if image:
            _add_image(document, source.parent, image.group(1), image.group(2))
            index += 1
            continue

        if stripped.startswith("|") and index + 1 < len(lines) and lines[index + 1].strip().startswith("|"):
            rows, index = _parse_table(lines, index)
            _add_table(document, rows)
            continue

        heading = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if heading:
            markdown_level = len(heading.group(1))
            word_level = max(1, markdown_level - 1)
            paragraph = document.add_paragraph(style=f"Heading {min(word_level, 3)}")
            _add_inline(paragraph, heading.group(2))
            index += 1
            continue

        if re.match(r"^\*\*Hình\s+\d+\.\*\*", stripped):
            paragraph = document.add_paragraph(style="Report Caption")
            _add_inline(paragraph, stripped)
            index += 1
            continue

        if stripped.startswith(">"):
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(1)
            paragraph.paragraph_format.right_indent = Cm(0.5)
            paragraph.paragraph_format.space_before = Pt(4)
            paragraph.paragraph_format.space_after = Pt(8)
            _add_inline(paragraph, stripped.lstrip("> "))
            for run in paragraph.runs:
                run.italic = True
                run.font.color.rgb = RGBColor.from_string("475569")
            index += 1
            continue

        bullet = re.match(r"^-\s+(.+)$", stripped)
        numbered = re.match(r"^(\d+)\.\s+(.+)$", stripped)
        if bullet or numbered:
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(0.8)
            paragraph.paragraph_format.first_line_indent = Cm(-0.5)
            prefix = "• " if bullet else f"{numbered.group(1)}. "
            content = bullet.group(1) if bullet else numbered.group(2)
            run = paragraph.add_run(prefix)
            run.bold = True
            _set_run_font(run, FONT_NAME, 13)
            _add_inline(paragraph, content)
            index += 1
            continue

        paragraph = document.add_paragraph()
        if stripped.startswith("**") and stripped.endswith("**"):
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        _add_inline(paragraph, stripped.rstrip("  "))
        index += 1


def convert(source: Path, output: Path) -> None:
    lines = source.read_text(encoding="utf-8").splitlines()
    document = Document()
    _configure_document(document)
    document.core_properties.title = "Báo cáo thực nghiệm Wazuh AI"
    document.core_properties.subject = "Tích hợp AI với Wazuh 4.x"
    document.core_properties.keywords = "Wazuh, SIEM, SOC, AI, CICIDS2017, FastAPI"
    document.core_properties.comments = "Generated from BAO_CAO_THUC_NGHIEM_WAZUH_AI.md"
    start = _add_cover(document, lines)
    _add_body(document, source, lines, start)
    output.parent.mkdir(parents=True, exist_ok=True)
    document.save(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    convert(args.source, args.output)
    print(f"Created {args.output} ({args.output.stat().st_size / 1024 / 1024:.2f} MB)")


if __name__ == "__main__":
    main()
