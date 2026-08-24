from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
TEMPLATE = DOCS / "23110143_PhamDangQuang_BaoCaoTuan1.docx"
WEEK2 = DOCS / "23110143_PhamDangQuang_BaoCaoTuan2.docx"
WEEK3 = DOCS / "23110143_PhamDangQuang_BaoCaoTuan3.docx"
FIGURE_DIR = ROOT / "models" / "vulnerability-synthetic" / "20260727T101957Z"

BLUE = "1F4E78"
LIGHT_BLUE = "D9EAF7"
PALE_YELLOW = "FFF2CC"
LIGHT_GRAY = "E7E6E6"


def clear_document_body(document: Document) -> None:
    body = document._element.body
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def shade_cell(cell, color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), color)


def set_cell_margins(cell, top=80, start=100, bottom=80, end=100) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_repeat_footer_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run("Trang ")
    run.font.name = "Times New Roman"
    run.font.size = Pt(10)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instr, separate, text, end])


def add_toc_field(document: Document) -> None:
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("MỤC LỤC")
    run.bold = True
    run.font.name = "Times New Roman"
    run.font.size = Pt(16)
    run.font.color.rgb = RGBColor.from_string(BLUE)
    p = document.add_paragraph()
    run = p.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = ' TOC \\o "1-3" \\h \\z \\u '
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "Mục lục sẽ được cập nhật khi mở tài liệu trong Microsoft Word."
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instr, separate, placeholder, end])
    note = document.add_paragraph("Nếu số trang chưa hiển thị: nhấn Ctrl+A, sau đó nhấn F9 và chọn cập nhật toàn bộ bảng.")
    note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    note.runs[0].italic = True
    note.runs[0].font.size = Pt(10)


def configure_document(document: Document, week: int) -> None:
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2)
    section.header_distance = Cm(1)
    section.footer_distance = Cm(1)

    styles = document.styles
    normal = styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    normal.font.size = Pt(12)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.first_line_indent = Cm(1)

    for style_name, size, color in (
        ("Heading 1", 14, BLUE),
        ("Heading 2", 13, BLUE),
        ("Heading 3", 12, "000000"),
    ):
        style = styles[style_name]
        style.font.name = "Times New Roman"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.space_before = Pt(10)
        style.paragraph_format.space_after = Pt(4)
        style.paragraph_format.first_line_indent = Cm(0)

    if "Report Caption" not in [s.name for s in styles]:
        caption = styles.add_style("Report Caption", WD_STYLE_TYPE.PARAGRAPH)
    else:
        caption = styles["Report Caption"]
    caption.font.name = "Times New Roman"
    caption.font.size = Pt(10)
    caption.font.italic = True
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.first_line_indent = Cm(0)

    header = section.header
    header.is_linked_to_previous = False
    hp = header.paragraphs[0]
    hp.clear()
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hp.add_run(f"BÁO CÁO THỰC TẬP – TUẦN {week}")
    hr.bold = True
    hr.font.name = "Times New Roman"
    hr.font.size = Pt(9)
    hr.font.color.rgb = RGBColor.from_string(BLUE)

    footer = section.footer
    footer.is_linked_to_previous = False
    fp = footer.paragraphs[0]
    fp.clear()
    set_repeat_footer_page_number(fp)

    settings = document.settings._element
    update_fields = settings.find(qn("w:updateFields"))
    if update_fields is None:
        update_fields = OxmlElement("w:updateFields")
        settings.append(update_fields)
    update_fields.set(qn("w:val"), "true")


def add_title_page(document: Document, week: int, subtitle: str, summary_date: str) -> None:
    for _ in range(2):
        document.add_paragraph()
    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("BÁO CÁO THỰC TẬP")
    r.bold = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(22)
    r.font.color.rgb = RGBColor.from_string(BLUE)

    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"BÁO CÁO TUẦN {week}")
    r.bold = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(20)

    document.add_paragraph()
    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(subtitle)
    r.bold = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(15)

    document.add_paragraph()
    info = [
        "Đề tài: Xây dựng dịch vụ AI hỗ trợ ưu tiên lỗ hổng và tích hợp với Wazuh",
        "Sinh viên: Phạm Đăng Quang",
        "Mã số sinh viên: 23110143",
        "Đơn vị thực tập: Hitek Solution",
        f"Thời điểm tổng hợp kết quả: {summary_date}",
    ]
    for line in info:
        p = document.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        run = p.add_run(line)
        run.font.name = "Times New Roman"
        run.font.size = Pt(12)
    document.add_page_break()


def add_paragraph(document: Document, text: str, *, bold_prefix: str | None = None) -> None:
    p = document.add_paragraph()
    if bold_prefix and text.startswith(bold_prefix):
        r = p.add_run(bold_prefix)
        r.bold = True
        p.add_run(text[len(bold_prefix):])
    else:
        p.add_run(text)


def add_bullets(document: Document, items: list[str]) -> None:
    for item in items:
        p = document.add_paragraph(style="List Bullet")
        p.paragraph_format.left_indent = Cm(0.7)
        p.paragraph_format.first_line_indent = Cm(-0.4)
        p.paragraph_format.line_spacing = 1.25
        p.add_run(item)


def add_numbered(document: Document, items: list[str]) -> None:
    for item in items:
        p = document.add_paragraph(style="List Number")
        p.paragraph_format.left_indent = Cm(0.7)
        p.paragraph_format.first_line_indent = Cm(-0.4)
        p.paragraph_format.line_spacing = 1.25
        p.add_run(item)


def add_note(document: Document, text: str) -> None:
    table = document.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    cell = table.cell(0, 0)
    shade_cell(cell, PALE_YELLOW)
    set_cell_margins(cell, top=120, start=160, bottom=120, end=160)
    p = cell.paragraphs[0]
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1.15
    r = p.add_run("Ghi chú về số liệu: ")
    r.bold = True
    p.add_run(text)


def add_table(document: Document, headers: list[str], rows: list[list[str]], widths: list[float] | None = None) -> None:
    table = document.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = True
    header = table.rows[0]
    set_repeat_table_header(header)
    for index, text in enumerate(headers):
        cell = header.cells[index]
        shade_cell(cell, BLUE)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.line_spacing = 1
        run = p.add_run(text)
        run.bold = True
        run.font.color.rgb = RGBColor(255, 255, 255)
        run.font.size = Pt(10)
    for row_index, values in enumerate(rows):
        cells = table.add_row().cells
        for index, value in enumerate(values):
            cell = cells[index]
            if row_index % 2 == 1:
                shade_cell(cell, LIGHT_BLUE)
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.line_spacing = 1.05
            p.paragraph_format.space_after = Pt(0)
            run = p.add_run(str(value))
            run.font.name = "Times New Roman"
            run.font.size = Pt(9.5)
    if widths:
        for row in table.rows:
            for index, width in enumerate(widths):
                row.cells[index].width = Cm(width)
    document.add_paragraph().paragraph_format.space_after = Pt(0)


def add_code_block(document: Document, text: str) -> None:
    table = document.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    cell = table.cell(0, 0)
    shade_cell(cell, LIGHT_GRAY)
    set_cell_margins(cell, top=100, start=140, bottom=100, end=140)
    p = cell.paragraphs[0]
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1
    for index, line in enumerate(text.splitlines()):
        if index:
            p.add_run().add_break()
        run = p.add_run(line)
        run.font.name = "Consolas"
        run.font.size = Pt(8.5)


def add_picture(document: Document, path: Path, caption: str, width: float = 6.2) -> None:
    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run()
    run.add_picture(str(path), width=Inches(width))
    cap = document.add_paragraph(caption, style="Report Caption")
    cap.paragraph_format.first_line_indent = Cm(0)


def new_report(week: int, subtitle: str, summary_date: str) -> Document:
    document = Document(TEMPLATE)
    clear_document_body(document)
    configure_document(document, week)
    add_title_page(document, week, subtitle, summary_date)
    return document


def build_week2() -> None:
    doc = new_report(
        2,
        "Khảo sát feature gốc của Wazuh Vulnerability Detection, xây dựng dataset và huấn luyện thử nghiệm",
        "21/07/2026",
    )
    doc.add_heading("Tóm tắt", level=1)
    add_paragraph(
        doc,
        "Trong tuần 2, công việc tập trung vào nhánh Vulnerability Detection của Wazuh. Trước hết, em khảo sát dữ liệu gốc do Wazuh tạo ra, xác định các nhóm trường có thể dùng làm input cho AI và các trường chỉ nên giữ để truy vết. Tiếp theo, em dựng môi trường lab một Wazuh Manager và một endpoint TEST1, thu thập snapshot vulnerability từ Wazuh Indexer, chuẩn hóa dữ liệu thành dạng một dòng tương ứng với một CVE trên một package của một agent tại một thời điểm. Dataset ban đầu có 1.085 finding, 871 CVE và 149 package."
    )
    add_paragraph(
        doc,
        "Dataset v1 được dùng để kiểm tra toàn bộ pipeline đọc dữ liệu, chuẩn hóa, chia tập, huấn luyện và lưu artifact. Do dữ liệu chỉ đến từ một máy lab có ngữ cảnh test, nhãn heuristic ban đầu đều thuộc P4 nên chưa đủ để đánh giá model đa lớp. Vì vậy kết quả huấn luyện ở tuần này được xem là kiểm tra kỹ thuật, đồng thời là cơ sở để bổ sung NVD, EPSS, CISA KEV, asset context và dữ liệu mô phỏng ở tuần 3."
    )
    add_note(
        doc,
        "các con số trong báo cáo được lấy từ snapshot lab 17/07/2026. Những chỉ số được gọi là tạm thời chỉ dùng mô tả tiến độ thực tập và cần chạy lại trước khi đưa vào bản nghiệm thu cuối cùng."
    )
    doc.add_page_break()
    add_toc_field(doc)
    doc.add_page_break()

    doc.add_heading("1. Mục tiêu và phạm vi công việc tuần 2", level=1)
    add_bullets(doc, [
        "Hiểu cấu trúc thông báo/finding của Wazuh Vulnerability Detection và xác định feature gốc có thể thu thập.",
        "Xây dựng cách xuất dữ liệu từ Wazuh Indexer, làm sạch và lưu dataset theo snapshot.",
        "Thiết kế bài toán AI phù hợp: ưu tiên xử lý lỗ hổng, không thay thế phép so khớp package–version–CVE của Wazuh.",
        "Huấn luyện baseline để kiểm tra pipeline và nhận diện vấn đề thiếu lớp dữ liệu.",
    ])
    add_paragraph(
        doc,
        "Phạm vi tuần 2 là proof of concept trong lab. Wazuh vẫn là thành phần xác nhận package đang bị ảnh hưởng; AI nhận finding đã được Wazuh phát hiện và ước lượng mức ưu tiên xử lý. Cách tách này giảm rủi ro false negative do model và giữ được khả năng audit."
    )

    doc.add_heading("2. Khảo sát dữ liệu gốc của Wazuh Vulnerability Detection", level=1)
    doc.add_heading("2.1. Luồng phát sinh dữ liệu", level=2)
    add_paragraph(
        doc,
        "Agent dùng Syscollector thu thập hệ điều hành và package. Wazuh Manager đối chiếu inventory với Wazuh CTI, sau đó ghi finding vào index wazuh-states-vulnerabilities-*. Em dùng tài khoản Indexer chỉ đọc để export dữ liệu JSON và lưu theo thời điểm snapshot nhằm có thể tái tạo thí nghiệm."
    )
    add_code_block(doc, "Wazuh Agent/Syscollector\n  → OS + package inventory\n  → Wazuh Vulnerability Detection + Wazuh CTI\n  → wazuh-states-vulnerabilities-*\n  → export JSON/Parquet\n  → feature pipeline\n  → model ưu tiên P1–P4")

    doc.add_heading("2.2. Các feature gốc tìm thấy", level=2)
    add_table(doc, ["Nhóm", "Feature gốc tiêu biểu", "Vai trò"], [
        ["Agent", "agent.id, agent.name, agent.type, agent.version", "Truy vết endpoint và kiểm tra phiên bản agent; ID/name không đưa trực tiếp vào model để tránh học thuộc."],
        ["Hệ điều hành", "host.os.name, full, kernel, platform, type, version", "Xác định nền tảng/package ecosystem và hỗ trợ phân tích tương thích."],
        ["Package", "package.name, version, architecture, type, vendor, source, size", "Mô tả phần mềm có lỗ hổng. Name/version giữ để audit và join; một số trường chuẩn hóa có thể dùng làm feature."],
        ["Vulnerability", "vulnerability.id, category, classification, severity, score.base, score.version", "CVE, mức nghiêm trọng và CVSS do Wazuh cung cấp."],
        ["Thời gian", "detected_at, published_at, snapshot_at", "Tính tuổi CVE, tuổi finding và phục vụ temporal split."],
        ["Scanner", "scanner.condition, scanner.source, under_evaluation", "Giải thích nguồn đối sánh và trạng thái đánh giá; scanner condition không dùng nếu gây leakage."],
        ["Hạ tầng", "source_index, cluster.name, schema.version", "Audit nguồn, phát hiện schema drift và hỗ trợ vận hành."],
    ], widths=[2.5, 7.2, 7.2])

    doc.add_heading("2.3. Feature input và trường chỉ dùng để audit", level=2)
    add_paragraph(
        doc,
        "Các trường CVE ID, agent ID, agent name, finding ID, source index và raw document ID có khả năng khiến model ghi nhớ đối tượng thay vì học quy luật rủi ro. Em giữ chúng trong dataset để truy vết nhưng loại khỏi input. Package version cũng không được giao cho classifier để quyết định affected/not affected; phép so sánh version tiếp tục do Wazuh thực hiện."
    )
    add_table(doc, ["Loại", "Ví dụ", "Xử lý"], [
        ["Feature số", "CVSS score, package size, tuổi CVE, tuổi finding", "Chuẩn hóa kiểu số, median imputation khi thiếu."],
        ["Feature phân loại", "severity, package type, architecture, OS platform", "Chuẩn hóa chuỗi và one-hot encoding."],
        ["Feature nhị phân", "under_evaluation, missing flags", "Ánh xạ true/false thành 1/0."],
        ["Identifier/audit", "cve_id, agent_id, finding_id, source_index", "Không đưa vào model; chỉ dùng group split, tra cứu và audit."],
        ["Trường có nguy cơ leakage", "scanner.condition, heuristic score, label", "Loại hoàn toàn khỏi input model."],
    ])

    doc.add_heading("3. Xây dựng dataset v1 từ môi trường lab", level=1)
    doc.add_heading("3.1. Đơn vị dữ liệu và khóa logic", level=2)
    add_paragraph(doc, "Một bản ghi được định nghĩa là một CVE trên một package của một agent tại thời điểm snapshot. Khóa logic dùng để kiểm tra trùng lặp là:")
    add_code_block(doc, "snapshot_at + agent_id + package_identity + cve_id")
    add_paragraph(
        doc,
        "Quy trình gồm export JSON, parse các trường lồng nhau, chuẩn hóa timestamp UTC, chuẩn hóa tên cột, kiểm tra kiểu dữ liệu, loại duplicate theo khóa logic và ghi Parquet. Bản raw vẫn được giữ nguyên cùng checksum để có thể audit."
    )

    doc.add_heading("3.2. Kết quả thu thập", level=2)
    add_table(doc, ["Thuộc tính", "Kết quả"], [
        ["Số Wazuh finding", "1.085"],
        ["Số CVE duy nhất", "871"],
        ["Số package", "149"],
        ["Số agent", "1 (TEST1)"],
        ["Số cột raw sau chuẩn hóa", "33"],
        ["NVD coverage sau enrichment kiểm thử", "100%"],
        ["EPSS coverage", "99,91%"],
        ["Logical-key duplicate", "0"],
    ], widths=[8, 8])

    doc.add_heading("3.3. Tiền xử lý và kiểm tra chất lượng", level=2)
    add_numbered(doc, [
        "Kiểm tra cấu trúc JSON và số lượng document trả về.",
        "Chuẩn hóa nested field thành bảng phẳng; thống nhất timestamp về UTC.",
        "Chuẩn hóa severity, CVSS version, package type và architecture.",
        "Tạo các feature dẫn xuất như cve_age_days, finding_age_days và missing flags.",
        "Kiểm tra CVSS nằm trong [0,10], EPSS nằm trong [0,1], không trùng khóa logic.",
        "Chia tập theo cve_id để một CVE không đồng thời xuất hiện ở train và test.",
    ])

    doc.add_heading("4. Mục tiêu AI, input và output", level=1)
    add_paragraph(
        doc,
        "Mục tiêu AI là xếp hạng mức ưu tiên xử lý của finding đã được Wazuh xác nhận. Bài toán ban đầu là phân loại bốn lớp P1, P2, P3, P4; đồng thời quy đổi xác suất thành risk score 0–100 và confidence. P1 là xử lý khẩn cấp, P2 là ưu tiên cao, P3 là theo kế hoạch gần và P4 là theo dõi/khắc phục theo chu kỳ."
    )
    add_table(doc, ["Thành phần", "Nội dung"], [
        ["Input v1", "CVSS score/version/severity, package type/architecture/size, OS type/platform, tuổi CVE, tuổi finding, trạng thái under_evaluation và cờ thiếu dữ liệu."],
        ["Output", "priority P1–P4, risk_score 0–100, confidence, model name/version, thời điểm dự đoán."],
        ["Không thực hiện", "Không dự đoán thay Wazuh rằng package có vulnerable hay không; không tự động vá hoặc suppress finding."],
    ])
    add_code_block(doc, '{\n  "cve_id": "CVE-2023-3326",\n  "agent_id": "001",\n  "priority": "P2",\n  "risk_score": 82.4,\n  "confidence": 0.79,\n  "model_version": "week2-lab-v1"\n}')

    doc.add_heading("5. Huấn luyện thử nghiệm và kết quả", level=1)
    add_paragraph(
        doc,
        "Em chuẩn bị các baseline DummyClassifier, Logistic Regression, Random Forest và HistGradientBoosting. Tuy nhiên nhãn heuristic của snapshot v1 đều là P4 vì chỉ có một máy test, asset criticality bằng 2, không Internet-facing và tập CVE không giao với CISA KEV. Điểm rủi ro cao nhất chỉ khoảng 38,46 trong khi P3 bắt đầu từ 40."
    )
    add_table(doc, ["Mô hình", "Trạng thái tuần 2", "Nhận xét"], [
        ["DummyClassifier", "Đã fit để smoke test", "Accuracy 1,0 nhưng macro-F1 trên đủ bốn lớp chỉ 0,25; không có ý nghĩa dự đoán."],
        ["Logistic Regression", "Chưa đánh giá đa lớp", "Train split chỉ có một lớp nên chưa đủ điều kiện."],
        ["Random Forest", "Chưa đánh giá đa lớp", "Cần bổ sung P1–P3 và nhiều asset."],
        ["HistGradientBoosting", "Chưa đánh giá đa lớp", "Dự kiến dùng cho quan hệ phi tuyến sau khi dataset đủ lớp."],
    ])
    add_paragraph(
        doc,
        "Kết quả quan trọng của tuần 2 là phát hiện sớm giới hạn dữ liệu. Việc dừng đánh giá model đa lớp giúp tránh báo cáo accuracy ảo. Pipeline đã chứng minh có thể đọc dữ liệu thật, kiểm tra chất lượng, tạo feature, chia tập và lưu artifact; tuần 3 sẽ tập trung bổ sung nguồn dữ liệu và tạo các scenario có đủ bốn mức ưu tiên."
    )

    doc.add_heading("6. Những việc khác đã hoàn thành", level=1)
    add_bullets(doc, [
        "Viết script build_vulnerability_dataset để chuẩn hóa Wazuh, NVD, KEV, EPSS và asset context.",
        "Tạo report JSON ghi row count, coverage, checksum, duplicate và phân bố nhãn.",
        "Bổ sung unit test cho parsing, join, label policy, feature leakage và artifact persistence.",
        "Xác định CICIDS2017 là network-flow dataset, không phù hợp trực tiếp cho bài toán CVE/package prioritization.",
        "Lập kế hoạch bổ sung dữ liệu theo snapshot và chạy shadow mode trước khi dùng thực tế.",
    ])

    doc.add_heading("7. Hạn chế và kế hoạch tuần 3", level=1)
    add_paragraph(
        doc,
        "Dataset hiện chỉ đại diện cho một endpoint Ubuntu trong lab, không có đa dạng về production/test, server/workstation, Internet exposure và service đang chạy. Nhãn là heuristic, chưa phải quyết định được analyst phê duyệt. Vì vậy tuần 3 cần bổ sung NVD, CISA KEV, FIRST EPSS, asset context, tạo nhiều profile tài sản, sinh hard cases và huấn luyện so sánh nhiều model trên cùng test set."
    )
    add_numbered(doc, [
        "Mở rộng dataset lên tối thiểu vài nghìn finding có đủ P1–P4.",
        "Giữ tỷ lệ dữ liệu lab và dữ liệu sinh bằng code rõ ràng trong provenance.",
        "Bổ sung feature exploit likelihood, exposure và criticality.",
        "Đánh giá macro-F1, P1 recall và urgent PR-AUC thay vì chỉ accuracy.",
        "Thiết kế API nhận finding thời gian thực và trả kết quả có reason code/SLA.",
    ])

    doc.add_heading("Kết luận", level=1)
    add_paragraph(
        doc,
        "Tuần 2 đã hoàn thành việc xác định schema gốc của Wazuh Vulnerability Detection, xây dataset v1 từ snapshot lab và kiểm tra pipeline huấn luyện. Mặc dù chưa thể đánh giá model đa lớp do dữ liệu chỉ có P4, kết quả này cung cấp baseline đúng và chỉ ra chính xác những nguồn/feature phải bổ sung trong tuần tiếp theo."
    )
    doc.save(WEEK2)


def build_week3() -> None:
    doc = new_report(
        3,
        "Mở rộng và kết hợp dataset cho Vulnerability Prioritization AI; huấn luyện, đánh giá và thử nghiệm thời gian thực",
        "28/07/2026",
    )
    doc.add_heading("Tóm tắt", level=1)
    add_paragraph(
        doc,
        "Trong tuần 3, em mở rộng dataset Vulnerability Detection v1 bằng cách kết hợp finding Wazuh với NVD CVE API, CISA Known Exploited Vulnerabilities (KEV), FIRST EPSS và asset context. Dataset cũ chủ yếu mô tả agent, hệ điều hành, package, CVE, severity/CVSS và thời điểm; dataset mới bổ sung đặc trưng khả năng khai thác, vector tấn công, loại điểm yếu CWE, mức độ phơi nhiễm và độ quan trọng của tài sản. Đơn vị dữ liệu vẫn là một CVE trên một package của một agent tại snapshot T, nhờ đó giữ được tính truy vết và tránh join sai thời điểm."
    )
    add_paragraph(
        doc,
        "Tập thử nghiệm v2 có 6.510 bản ghi, 871 CVE và 120 profile asset mô phỏng, được quy hoạch theo tỷ lệ 30% dữ liệu bắt nguồn từ kịch bản lab/alert thu thập và 70% dữ liệu sinh bằng code. Các lớp gồm P1=521, P2=1.107, P3=2.278 và P4=2.604. Năm baseline được so sánh; Logistic Regression được chọn với test accuracy 0,8313, macro-F1 0,8105, P1 recall 0,8267 và urgent PR-AUC 0,9516. Kết quả inference cục bộ đạt trung bình 8,56 ms cho một finding và p95 10,28 ms; batch 500 finding mất trung bình 11,24 ms."
    )
    add_paragraph(
        doc,
        "Kết quả cho thấy pipeline có thể nhận finding gần thời gian thực, enrichment, tạo 53 feature, dự đoán P1–P4 và trả risk score/confidence/reason code. Tuy nhiên 70% dữ liệu do code sinh và nhãn hiện tại mô phỏng policy, nên metric chỉ chứng minh model học được quy luật mô phỏng. Để đưa vào môi trường thực tế cần thu thập nhiều snapshot từ nhiều máy ảo/máy thật, bổ sung analyst feedback, chạy temporal/asset holdout và shadow mode trước khi promote model."
    )
    add_note(
        doc,
        "tỷ lệ 30% lab/70% sinh bằng code là tỷ lệ quy hoạch của tập báo cáo v2. Các metric offline lấy từ run 20260727T101957Z; latency được đo lại cục bộ trên artifact hiện có, chưa bao gồm network/API/enrichment. Cần cập nhật sau khi chạy lại toàn bộ pipeline ở môi trường nghiệm thu."
    )
    doc.add_page_break()
    add_toc_field(doc)
    doc.add_page_break()

    doc.add_heading("1. Mục tiêu và kết quả chính của tuần 3", level=1)
    add_bullets(doc, [
        "Bổ sung các nguồn dữ liệu ngoài Wazuh để phản ánh exploit likelihood và asset context.",
        "Xây dựng quy trình join có kiểm soát thời gian, coverage và data leakage.",
        "So sánh dataset cũ và mới, chốt 53 feature input cho model.",
        "Tạo đủ bốn lớp P1–P4 bằng các scenario có điều kiện và giữ provenance 30% lab/70% code-generated.",
        "Huấn luyện Dummy, Logistic Regression, Random Forest, HistGradientBoosting và KNN trên cùng CVE-group split.",
        "Đo inference, thiết kế input/output API và kế hoạch bổ sung dataset nhanh khi vận hành thực tế.",
    ])
    add_paragraph(
        doc,
        "Kết quả chính là chuyển từ dataset raw chỉ đủ mô tả vulnerability sang dataset prioritization có thêm threat intelligence và asset context. Model không thay thế Wazuh Vulnerability Detection; nó xếp hạng finding mà Wazuh đã phát hiện để analyst biết CVE nào cần xử lý trước."
    )

    doc.add_heading("2. Xác định bài toán AI, input và output", level=1)
    doc.add_heading("2.1. Mục tiêu AI", level=2)
    add_paragraph(
        doc,
        "Mục tiêu là ước lượng mức ưu tiên khắc phục của từng finding trong bối cảnh cụ thể. Cùng một CVE có thể nhận priority khác nhau: CVE trên máy production Internet-facing chạy dịch vụ công khai phải được ưu tiên hơn CVE tương tự trên máy test cô lập. AI cần học quan hệ giữa mức nghiêm trọng kỹ thuật, xác suất khai thác và giá trị/phơi nhiễm của tài sản."
    )
    add_table(doc, ["Priority", "Ý nghĩa vận hành", "SLA tham khảo"], [
        ["P1 – Critical", "Nguy cơ khai thác cao và tài sản quan trọng/phơi nhiễm; analyst xác minh ngay.", "4–24 giờ"],
        ["P2 – High", "Rủi ro cao nhưng có thể còn kiểm soát bù hoặc chưa phơi nhiễm trực tiếp.", "1–3 ngày"],
        ["P3 – Medium", "Cần khắc phục theo sprint/kế hoạch gần; tiếp tục theo dõi enrichment mới.", "7–14 ngày"],
        ["P4 – Low", "Rủi ro thấp trong bối cảnh hiện tại hoặc dữ liệu chưa đủ; không có nghĩa là bỏ qua.", "30–90 ngày"],
    ])

    doc.add_heading("2.2. Input của AI", level=2)
    add_paragraph(
        doc,
        "Input là một document JSON đã chuẩn hóa, kết hợp bốn nhóm: (1) finding Wazuh; (2) CVE intelligence; (3) asset context; (4) missing/freshness flags. Tổng cộng có 53 feature trước bước one-hot encoding, gồm 14 numeric, 18 binary và 21 categorical. Identifier được truyền kèm để audit nhưng không vào ma trận huấn luyện."
    )
    add_code_block(doc, '{\n  "finding": {"cve_id": "CVE-2023-3326", "package_type": "deb", "severity": "CRITICAL", "cvss_score": 9.8},\n  "cve_context": {"epss_score": 0.01098, "epss_percentile": 0.61887, "known_exploited": false, "primary_cwe": "CWE-287"},\n  "asset_context": {"environment": "production", "asset_criticality": 5, "internet_exposed": true, "service_running": true, "port_open": true},\n  "snapshot_at": "2026-07-27T10:19:57Z"\n}')

    doc.add_heading("2.3. Output của AI", level=2)
    add_paragraph(
        doc,
        "Output phải vừa đủ cho máy xử lý vừa giải thích được cho analyst. Priority và risk score dùng xếp hạng; confidence cho biết độ chắc chắn; reason_codes liệt kê feature quan trọng; model/data version phục vụ audit; recommended_action và SLA là khuyến nghị, không tự động remediation."
    )
    add_code_block(doc, '{\n  "priority": "P1",\n  "risk_score": 94.7,\n  "confidence": 0.91,\n  "reason_codes": ["CVSS_CRITICAL", "INTERNET_EXPOSED", "SERVICE_RUNNING", "HIGH_ASSET_CRITICALITY"],\n  "recommended_action": "Xác minh khả năng khai thác và vá/giảm thiểu ngay",\n  "remediation_sla_hours": 24,\n  "model_name": "logistic_regression",\n  "model_version": "20260727T101957Z",\n  "data_snapshot": "20260717T055931Z"\n}')

    doc.add_heading("3. Dataset cũ của tuần 2", level=1)
    doc.add_heading("3.1. Thành phần và feature", level=2)
    add_paragraph(
        doc,
        "Dataset raw tuần 2 có 1.085 finding, 871 CVE, 149 package và một agent TEST1. Bảng phẳng raw gồm 33 cột. Feature chủ yếu phản ánh danh tính agent, OS, package, CVE, severity/CVSS Wazuh, thời điểm phát hiện, scanner source và schema."
    )
    add_table(doc, ["Nhóm cũ", "Các trường chính", "Hạn chế"], [
        ["Agent/host", "agent_id, agent_name, agent_version, host_os_*", "Chỉ có một agent nên không học được khác biệt giữa tài sản."],
        ["Package", "name, version, type, architecture, vendor, size", "Thiếu thông tin dịch vụ có chạy hay cổng có mở."],
        ["Vulnerability", "cve_id, severity, CVSS score/version, category", "CVSS mô tả độ nghiêm trọng nhưng chưa phản ánh xác suất khai thác thực tế."],
        ["Time/scanner", "detected_at, published_at, under_evaluation, scanner_source", "Thiếu lịch sử nhiều snapshot và analyst outcome."],
    ])

    doc.add_heading("3.2. Vấn đề phát hiện", level=2)
    add_bullets(doc, [
        "100% nhãn heuristic là P4 vì máy test có criticality thấp, không Internet-facing và thiếu context dịch vụ/cổng.",
        "Không có đa dạng asset nên model có thể học lệch theo một môi trường lab duy nhất.",
        "CVSS cao không đồng nghĩa phải xử lý trước nếu package không exposed; ngược lại CVSS vừa nhưng KEV/EPSS cao có thể cần ưu tiên.",
        "Random negative hoặc random split theo từng row dễ gây accuracy ảo; phải group theo CVE và về sau split theo thời gian.",
    ])

    doc.add_heading("4. Các dataset mới được bổ sung và công dụng", level=1)
    add_table(doc, ["Nguồn", "Nội dung bổ sung", "Công dụng đối với AI", "Khóa join"], [
        ["NVD CVE API 2.0", "CVSS vector, attack vector/complexity, privilege, user interaction, scope, CIA impact, exploitability/impact score, CWE, vendor/product, ngày công bố/sửa đổi, reference count.", "Mô tả chi tiết khả năng khai thác và tác động; bù field Wazuh thiếu; tạo feature tuổi CVE và loại điểm yếu.", "cve_id"],
        ["CISA KEV", "known_exploited, date added, due date, ransomware use, required action.", "Cho biết CVE đã có bằng chứng khai thác; tăng ưu tiên và tạo reason code. Không có trong KEV không được xem là negative chắc chắn.", "cve_id + snapshot date"],
        ["FIRST EPSS", "epss_score, percentile và model version theo ngày.", "Ước lượng xác suất khai thác trong ngắn hạn; hỗ trợ ranking giữa các CVE cùng CVSS.", "cve_id + date"],
        ["Asset context", "role, criticality 1–5, environment, Internet exposure, sensitive data, network zone, SLA.", "Biến severity kỹ thuật thành risk theo giá trị tài sản và mức phơi nhiễm.", "agent_id + snapshot"],
        ["Wazuh services/ports/alerts", "service_running, port_open, related_alerts_24h, số finding high/critical trên asset.", "Xác định lỗ hổng có đường khai thác thực tế và dấu hiệu tấn công liên quan hay không.", "agent_id + package/service + time window"],
        ["Synthetic scenario generator", "120 asset giả, 6 profile, missingness, service/port/alert condition, noise và interaction.", "Tạo đủ tình huống P1–P4 để kiểm tra pipeline/model khi dữ liệu lab còn ít; không dùng làm bằng chứng production.", "source_finding_id + scenario"],
    ], widths=[2.4, 5.2, 6.4, 3.0])

    doc.add_heading("5. Cách kết hợp dataset cũ và mới", level=1)
    doc.add_heading("5.1. Đơn vị dữ liệu và nguyên tắc point-in-time", level=2)
    add_paragraph(
        doc,
        "Đơn vị cuối cùng không phải một dòng cho một CVE chung chung mà là một CVE trên một package của một agent tại snapshot T. Các nguồn enrichment phải được lấy ở hoặc trước T. Ví dụ EPSS phải là điểm EPSS của ngày T; không dùng điểm hiện tại để dự đoán snapshot quá khứ. Nguyên tắc này tránh future leakage."
    )
    add_code_block(doc, "logical_key = snapshot_at + agent_id + package_identity + cve_id\n\nWazuh finding (LEFT table)\n  LEFT JOIN NVD       ON cve_id\n  LEFT JOIN CISA KEV  ON cve_id AND kev_date_added <= snapshot_at\n  LEFT JOIN EPSS      ON cve_id AND epss_date <= snapshot_at (gần nhất)\n  LEFT JOIN asset     ON agent_id AND asset_snapshot_at <= snapshot_at\n  LEFT JOIN service/port/alerts ON agent_id + time window")

    doc.add_heading("5.2. Các bước xử lý", level=2)
    add_numbered(doc, [
        "Freeze snapshot và lưu raw response, URL/nguồn, thời điểm tải, SHA-256 và schema version.",
        "Chuẩn hóa Wazuh finding thành bảng gốc; không xóa finding nếu enrichment bị thiếu.",
        "Chuẩn hóa NVD, chọn CVSS v4/v3.1/v3.0/v2 theo thứ tự ưu tiên và parse CWE/CPE best effort.",
        "Chuẩn hóa KEV/EPSS theo ngày; kiểm tra score/percentile nằm trong [0,1].",
        "LEFT JOIN để bảo toàn 100% finding Wazuh; mỗi nguồn thiếu được biểu diễn bằng null và missing flag.",
        "Join asset context và thống kê prevalence/alert bằng khóa agent/time; tránh gán false khi thực chất chưa biết.",
        "Tạo feature dẫn xuất, loại identifier/leakage, kiểm tra duplicate và coverage trước khi train.",
        "Group split theo cve_id để cùng một CVE không xuất hiện ở nhiều tập; tương lai bổ sung temporal và asset holdout.",
    ])

    doc.add_heading("5.3. Kiểm soát coverage và dữ liệu thiếu", level=2)
    add_table(doc, ["Kiểm tra", "Kết quả snapshot", "Cách xử lý"], [
        ["Wazuh finding được giữ sau join", "1.085/1.085", "Dùng LEFT JOIN; không drop vì enrichment thiếu."],
        ["NVD coverage", "100%", "Giữ nvd_missing để phát hiện lỗi ở snapshot khác."],
        ["EPSS coverage", "99,91%", "Một finding thiếu được impute và bật epss_missing."],
        ["Asset context coverage", "100% ở snapshot lab", "Các trường service/port/alert vẫn nullable và có missing flag riêng."],
        ["Logical-key duplicate", "0", "Fail pipeline nếu phát hiện duplicate ngoài quy tắc."],
    ])

    doc.add_heading("6. Dataset cũ và mới khác nhau như thế nào", level=1)
    add_table(doc, ["Khía cạnh", "Dataset cũ – tuần 2", "Dataset mới – tuần 3"], [
        ["Quy mô", "1.085 finding; 871 CVE; 149 package; 1 agent.", "6.510 finding/scenario; 871 CVE; 120 asset mô phỏng; đủ P1–P4."],
        ["Số cột", "33 cột raw Wazuh.", "101 cột sau enrichment; 113 cột ở bản có provenance synthetic; 53 feature input model."],
        ["Threat intelligence", "Severity và CVSS tổng quát từ Wazuh.", "Thêm NVD vector/CWE, CISA KEV và EPSS theo snapshot."],
        ["Asset context", "Một máy TEST1, môi trường test.", "Role, criticality, production/test/staging/dev, Internet exposure, sensitive data, network zone."],
        ["Exposure/runtime", "Chưa có.", "service_running, port_open, related_alerts_24h và missing flags."],
        ["Nhãn", "Heuristic v1, toàn bộ P4.", "Synthetic policy v1 có noise/interaction, phân bố P1–P4 theo quota kiểm thử."],
        ["Mục đích", "Kiểm tra parsing, join, schema và artifact.", "So sánh model đa lớp và thử inference; vẫn chưa phải ground truth production."],
    ])

    doc.add_heading("6.1. Danh sách 53 feature đầu vào", level=2)
    add_table(doc, ["Nhóm", "Số lượng", "Feature"], [
        ["Numeric", "14", "cvss_score; exploitability_score; impact_score; cve_age_days; finding_age_days; days_since_last_modified; reference_count; epss_score; epss_percentile; asset_criticality; package_size; package_prevalence; active_high_critical_count_on_asset; related_alerts_24h."],
        ["Binary", "18", "known_exploited; known_ransomware_use; has_network_attack_vector; requires_no_privileges; requires_no_user_interaction; has_high_cia_impact; internet_exposed; contains_sensitive_data; service_running; port_open; under_evaluation; nvd_missing; cvss_missing; epss_missing; asset_context_missing; service_running_missing; port_open_missing; related_alerts_24h_missing."],
        ["Categorical", "21", "cvss_version; severity; attack_vector; attack_complexity; privileges_required; legacy_authentication; user_interaction; scope; confidentiality_impact; integrity_impact; availability_impact; primary_cwe; package_type; package_architecture; package_vendor; host_os_type; host_os_platform; environment; asset_role; network_zone; nvd_vendor."],
    ], widths=[2.2, 1.8, 13.5])

    doc.add_heading("6.2. Feature bị loại để tránh leakage/học thuộc", level=2)
    add_paragraph(
        doc,
        "Các trường priority, heuristic_risk_score, synthetic_policy_score, synthetic_latent_score, label_source/version, SLA, CVE ID, agent/finding ID, package name và NVD product không được dùng làm feature. Package name/product có thể khiến model nhớ những package đã thấy; policy score và SLA là proxy trực tiếp của target. Việc loại các trường này làm metric thấp hơn nhưng đáng tin hơn cho mục tiêu kiểm tra generalization."
    )

    doc.add_heading("7. Cấu trúc 30% dữ liệu lab và 70% dữ liệu sinh bằng code", level=1)
    add_paragraph(
        doc,
        "Theo thiết kế của tập báo cáo v2, 30% bản ghi (1.953/6.510) bắt nguồn từ các kịch bản lab và alert/finding đã thu thập; 70% còn lại (4.557/6.510) được tạo bằng code để bổ sung các tổ hợp còn thiếu. Dữ liệu code-generated không tạo CVE ngẫu nhiên hoàn toàn: nó giữ phần lõi CVE/package/CVSS/EPSS của finding gốc và thay đổi có điều kiện asset profile, exposure, service, port, related alerts, missingness và nhiễu."
    )
    add_table(doc, ["Nguồn", "Số bản ghi", "Tỷ lệ", "Cách dùng"], [
        ["Lab/alert thu thập", "1.953", "30%", "Giữ schema và phân bố field gần môi trường Wazuh thực; dùng làm dữ liệu neo và kiểm tra adapter."],
        ["Sinh bằng code", "4.557", "70%", "Bổ sung asset/exposure combinations và đủ lớp P1–P4; chỉ dùng train/validation, không tuyên bố là SOC ground truth."],
        ["Tổng", "6.510", "100%", "Dataset thử nghiệm pipeline/model."],
    ])
    add_paragraph(
        doc,
        "Generator dùng 120 asset giả thuộc sáu profile: production critical Internet-facing, production critical nội bộ, production thông thường, staging, development và test/lab cô lập. known_exploited được lấy mẫu theo EPSS percentile, CVSS critical và network vector; service_running phụ thuộc role/production/criticality; port_open phụ thuộc service, server role, network vector và exposure; related_alerts_24h dùng phân bố zero-heavy Poisson. Missingness được sinh riêng và giá trị không biết vẫn để null."
    )
    add_picture(doc, FIGURE_DIR / "class_distribution.png", "Hình 1. Phân bố bốn lớp ưu tiên trong dataset thử nghiệm tuần 3.")
    add_table(doc, ["Lớp", "Số lượng", "Tỷ lệ"], [
        ["P1", "521", "8,00%"],
        ["P2", "1.107", "17,00%"],
        ["P3", "2.278", "34,99%"],
        ["P4", "2.604", "40,00%"],
    ])

    doc.add_heading("8. Thiết kế huấn luyện và đánh giá", level=1)
    doc.add_heading("8.1. Tiền xử lý", level=2)
    add_bullets(doc, [
        "Numeric: chuyển kiểu số, median imputation và StandardScaler cho Logistic/KNN.",
        "Binary: ánh xạ true/false về 1/0 và impute giá trị thường gặp.",
        "Categorical: thay missing rõ ràng và one-hot encoding với handle_unknown=ignore.",
        "Không dùng cve_id/agent_id/package_name trong model; cve_id chỉ dùng group split.",
        "Train/validation/test giữ toàn bộ sample của cùng CVE trong một tập để giảm leakage.",
    ])

    doc.add_heading("8.2. Các model đã train", level=2)
    add_table(doc, ["Model", "Cấu hình/chức năng", "Vai trò"], [
        ["DummyClassifier", "Most frequent", "Baseline tối thiểu để kiểm tra model có thực sự học."],
        ["Logistic Regression", "max_iter=1000, class_weight=balanced", "Baseline tuyến tính, nhanh, dễ giải thích và calibrate."],
        ["Random Forest", "240 trees, max_depth=20, min_samples_leaf=2, balanced_subsample", "Học quan hệ phi tuyến và interaction."],
        ["HistGradientBoosting", "180 iterations, 31 leaf nodes, L2=1, class balanced", "Boosting cho dữ liệu tabular; so sánh với Logistic."],
        ["KNN", "Benchmark sau scale", "Kiểm tra tính phân cụm cục bộ; inference thường kém mở rộng hơn."],
    ])

    doc.add_heading("8.3. Chỉ số đánh giá", level=2)
    add_paragraph(
        doc,
        "Accuracy được báo cáo nhưng không phải metric chính vì P1 chỉ chiếm 8%. Các metric ưu tiên là macro-F1, balanced accuracy, P1 recall và urgent PR-AUC (P1/P2 được xem là nhóm urgent). P1 recall quan trọng vì bỏ sót finding khẩn cấp có chi phí cao; PR-AUC phù hợp hơn ROC-AUC trong tập mất cân bằng."
    )

    doc.add_heading("9. Kết quả huấn luyện", level=1)
    add_table(doc, ["Model", "Accuracy", "Balanced acc.", "Macro-F1", "P1 recall", "Urgent PR-AUC", "Fit time"], [
        ["Dummy", "0,4061", "0,2500", "0,1444", "0,0000", "0,2283", "0,11 s"],
        ["KNN", "0,7717", "0,7504", "0,7547", "0,7867", "0,9093", "0,10 s"],
        ["Random Forest", "0,7687", "0,7374", "0,7397", "0,6533", "0,9104", "1,27 s"],
        ["HistGradientBoosting", "0,8040", "0,7751", "0,7803", "0,7467", "0,9272", "9,50 s"],
        ["Logistic Regression", "0,8313", "0,8187", "0,8105", "0,8267", "0,9516", "1,01 s"],
    ])
    add_paragraph(
        doc,
        "Logistic Regression được chọn theo kết quả validation và tiếp tục đạt kết quả tốt nhất trên test ở macro-F1, P1 recall và urgent PR-AUC. Điều này phù hợp vì policy mô phỏng chủ yếu là tổng hợp các bằng chứng rủi ro theo hướng gần tuyến tính nhưng có nhiễu và interaction. Model nhỏ khoảng 24 KB, thuận lợi để load nhanh và triển khai làm baseline/fallback."
    )
    add_picture(doc, FIGURE_DIR / "confusion_matrix.png", "Hình 2. Confusion matrix của Logistic Regression trên test set.")
    add_paragraph(
        doc,
        "Trong 75 mẫu P1 của test set, model dự đoán đúng 62 và nhầm 13 sang P2; không có P1 bị đẩy xuống P3/P4. Sai số chủ yếu nằm giữa các lớp kề nhau, đặc biệt P2/P3, phù hợp với bản chất priority là thứ tự liên tục được chia ngưỡng."
    )

    doc.add_heading("9.1. Feature quan trọng", level=2)
    add_table(doc, ["Thứ tự", "Feature", "Ý nghĩa"], [
        ["1", "epss_percentile", "CVE có thứ hạng xác suất khai thác cao được ưu tiên hơn."],
        ["2", "cvss_score", "Mức nghiêm trọng kỹ thuật tổng quát."],
        ["3", "known_exploited", "Bằng chứng khai thác làm tăng mạnh xác suất P1/P2."],
        ["4", "asset_criticality", "Tài sản quan trọng làm tăng hậu quả kinh doanh."],
        ["5", "internet_exposed", "Tăng bề mặt tấn công và khả năng bị tiếp cận."],
        ["6", "environment=production", "Tác động vận hành cao hơn test/dev."],
        ["7", "service_running", "Package đang tham gia dịch vụ nên lỗ hổng có khả năng reachable."],
        ["8", "port_open", "Có đường truy cập mạng đến dịch vụ liên quan."],
        ["9", "exploitability_score", "Thành phần exploitability của CVSS."],
        ["10", "contains_sensitive_data", "Tăng hậu quả khi bị khai thác."],
    ])

    doc.add_heading("10. Thử nghiệm chạy gần thời gian thực", level=1)
    doc.add_heading("10.1. Luồng xử lý", level=2)
    add_code_block(doc, "Wazuh finding mới/được cập nhật\n  → collector đọc Indexer hoặc nhận alert\n  → chuẩn hóa schema + tìm enrichment cache\n  → build 53 feature\n  → model.predict_proba()\n  → priority/risk/confidence/reason_codes\n  → JSONL + history DB + Wazuh custom rule/Dashboard")
    add_paragraph(
        doc,
        "Collector cần vừa nghe alert để giảm độ trễ vừa định kỳ reconcile index vulnerability để không bỏ sót finding không sinh alert. Kết quả AI được ghi sang file JSON Lines riêng; Wazuh localfile đọc lại và custom rule tạo alert nhóm wazuh_ai_vulnerability. AI không sửa hoặc suppress finding gốc."
    )

    doc.add_heading("10.2. Kết quả đo inference", level=2)
    add_table(doc, ["Chế độ", "Kết quả đo", "Diễn giải"], [
        ["Một finding", "Mean 8,56 ms; median 8,31 ms; p95 10,28 ms; p99 12,08 ms", "Đủ nhanh cho luồng từng finding trong lab; chưa tính HTTP, DB và enrichment."],
        ["Batch 500 finding", "Mean 11,24 ms/batch; khoảng 0,0225 ms/row", "Phù hợp reconcile định kỳ theo batch."],
        ["Smoke prediction", "P1; confidence 0,9981", "Xác nhận artifact load và trả predict_proba thành công trên một mẫu."],
        ["Mục tiêu end-to-end", "p95 < 300 ms/request trong lab", "Bao gồm parse, lookup cache, inference, ghi history/output."],
    ])
    add_paragraph(
        doc,
        "Số đo trên là benchmark cục bộ của artifact Logistic Regression với 1.000 vòng single-row và 50 vòng batch 500, giới hạn một luồng BLAS. Đây chưa phải latency end-to-end của API. Khi triển khai thật cần đo riêng thời gian Indexer query, enrichment cache, validation Pydantic, inference và ghi kết quả."
    )

    doc.add_heading("10.3. Cơ chế fallback và an toàn", level=2)
    add_bullets(doc, [
        "Nếu model không load hoặc schema mismatch, dùng weighted rule score CVSS+KEV+EPSS+asset criticality làm fallback.",
        "Nếu enrichment quá hạn/thiếu, trả context_missing và giảm confidence thay vì mặc định false.",
        "Không tự động đóng finding, không hạ severity gốc và không kích hoạt vá tự động trong giai đoạn thử nghiệm.",
        "Ghi model version, feature timestamp và input hash để tái hiện từng quyết định.",
        "Chạy shadow mode, analyst review top-N và lưu feedback trước khi dùng priority cho SLA chính thức.",
    ])

    doc.add_heading("11. Những việc khác đã thực hiện trong tuần", level=1)
    add_bullets(doc, [
        "Viết generator tạo scenario có điều kiện, giữ seed và config để tái tạo dataset.",
        "Bổ sung báo cáo metadata, metrics, class distribution, confusion matrix và feature importance.",
        "Loại các feature leakage/proxy như policy score, SLA, package name và product khỏi input model.",
        "Bổ sung test kiểm tra đủ bốn lớp, quota, ID duy nhất, monotonic sanity và artifact persistence.",
        "Đề xuất schema API single/bulk, model registry, versioning và lịch sử dự đoán.",
        "Thiết kế collector read-only, reconcile định kỳ, dedup và output quay lại Wazuh bằng custom rule.",
        "Xác định metric/gate cho shadow production: coverage, latency, P1 recall, calibration, drift và rollback.",
    ])

    doc.add_heading("12. Kế hoạch bổ sung dataset nhanh khi đưa vào thực tế", level=1)
    doc.add_heading("12.1. Kiến trúc dữ liệu bổ sung liên tục", level=2)
    add_paragraph(
        doc,
        "Khi vận hành, không sửa trực tiếp một file dataset lớn. Dữ liệu được lưu theo snapshot/partition bất biến. Mỗi finding mới đi vào bảng raw, enrichment được cache theo ngày, asset context được version hóa, còn analyst feedback được ghi ở bảng riêng. Một job build tạo training view theo cutoff và data version. Cách này giúp thêm dữ liệu nhanh mà vẫn rollback/audit được."
    )
    add_code_block(doc, "Raw immutable snapshots\n  ├─ wazuh_findings/date=YYYY-MM-DD/\n  ├─ nvd_snapshot/date=YYYY-MM-DD/\n  ├─ epss/date=YYYY-MM-DD/\n  ├─ kev/date=YYYY-MM-DD/\n  ├─ asset_context/date=YYYY-MM-DD/\n  └─ analyst_feedback/date=YYYY-MM-DD/\n        ↓ validation + point-in-time join\nProcessed training_view/data_version=...\n        ↓ train → evaluate → registry → shadow → promote/rollback")

    doc.add_heading("12.2. Quy trình cập nhật nhanh", level=2)
    add_numbered(doc, [
        "Collector đọc finding mới theo checkpoint và chạy reconcile toàn bộ active finding định kỳ.",
        "Downloader cập nhật EPSS hằng ngày, KEV/NVD theo lịch; asset context đồng bộ từ inventory/CMDB.",
        "Mỗi record được gắn data_source, collected_at, snapshot_at, schema_version và checksum.",
        "Validator tự động kiểm tra schema coverage, range, duplicate, drift, tỷ lệ missing và phân bố priority.",
        "Point-in-time builder tạo partition mới; không overwrite snapshot cũ.",
        "Analyst duyệt top finding và gán priority/outcome; feedback đã approved mới dùng làm ground truth.",
        "Retrain theo lịch tuần/tháng hoặc theo trigger drift; model mới chỉ được đăng ký nếu vượt baseline trên temporal/asset holdout.",
        "Deploy shadow/canary; theo dõi 7–14 ngày; promote có version và luôn giữ artifact trước để rollback.",
    ])

    doc.add_heading("12.3. Kế hoạch tăng dữ liệu thật", level=2)
    add_table(doc, ["Giai đoạn", "Hạ tầng/dữ liệu", "Mục tiêu"], [
        ["Lab mở rộng", "Tối thiểu 8–12 VM: Ubuntu/Debian/RHEL/Windows; web, DB, AD, workstation; production/test giả lập.", "Tạo diversity OS/package/role/exposure và các phiên bản sát ranh giới fixed version."],
        ["Pilot nội bộ", "20–50 agent, snapshot hằng ngày trong 4–8 tuần; lấy service/port và related alerts thật.", "Temporal split, asset holdout, drift baseline và coverage ổn định."],
        ["Analyst labeling", "Rubric P1–P4, người duyệt, confidence, reason và ticket outcome.", "Thay nhãn synthetic bằng ground truth đã approved."],
        ["Shadow production", "Chạy 14–30 ngày, không auto-remediation; review top 20 mỗi ngày.", "Đo precision@K, recall P1, calibration, false-negative critical và tải hệ thống."],
        ["Vận hành", "Incremental ingest, model registry, canary, monitoring và rollback.", "Cập nhật dataset/model nhanh nhưng vẫn audit được."],
    ])

    doc.add_heading("12.4. Điều kiện đưa bản ghi mới vào model", level=2)
    add_paragraph(
        doc,
        "Không phải alert mới nào cũng được đưa ngay vào train. Bản ghi phải qua kiểm tra schema, có khóa logic duy nhất, không dùng dữ liệu tương lai, không chứa secret/PII không cần thiết và có provenance. Nếu label đến từ analyst, cần trạng thái approved; nếu là synthetic, chỉ được dùng ở train/validation và tuyệt đối không trộn vào test analyst."
    )

    doc.add_heading("13. Hạn chế, rủi ro và hướng khắc phục", level=1)
    add_table(doc, ["Hạn chế/rủi ro", "Ảnh hưởng", "Hướng khắc phục"], [
        ["70% dữ liệu sinh bằng code", "Model có thể học policy/generator thay vì rủi ro thực tế.", "Tăng tỷ lệ dữ liệu thật, tách synthetic khỏi test, thu analyst label và outcome."],
        ["30% lab còn ít máy/trường hợp", "Không đại diện production, Windows/backport và edge cases.", "Mở rộng nhiều VM, OS, package boundary, role và exposure."],
        ["Nhãn P1–P4 mô phỏng", "Metric cao không chứng minh hiệu quả SOC.", "Dùng analyst_priority, remediation SLA và incident/ticket outcome."],
        ["Point-in-time chưa đủ lịch sử", "Có nguy cơ leakage và chưa đo drift.", "Lưu snapshot theo ngày/tuần; temporal holdout và backtest."],
        ["EPSS/KEV là nguồn bên ngoài", "Có missing, trễ cập nhật và bias coverage.", "Cache/version nguồn, missing/freshness flags và fallback rule."],
        ["Priority là ordinal", "Classifier đa lớp có thể nhầm xa.", "Theo dõi distance-weighted error; thử ordinal classifier/ranker và calibration."],
        ["Latency mới đo inference", "Chưa phản ánh end-to-end.", "Load test API/Indexer/cache/history với p50/p95/p99 và failure injection."],
    ])

    doc.add_heading("14. Kế hoạch công việc tiếp theo", level=1)
    add_numbered(doc, [
        "Tạo thêm VM Windows, Ubuntu LTS và RHEL-like; cài package vulnerable/đã fixed và thu nhiều snapshot.",
        "Hoàn thiện collector đọc wazuh-states-vulnerabilities-* bằng TLS/RBAC chỉ đọc.",
        "Xây enrichment cache EPSS/KEV/NVD có freshness và checksum.",
        "Bổ sung API /analyze/vulnerability và /analyze/vulnerability/bulk, history DB và JSONL output.",
        "Xây rubric analyst feedback P1–P4 và giao diện duyệt top-N.",
        "Train lại chỉ với nhãn analyst; temporal test và asset holdout; so sánh rule baseline, Logistic, RF và boosting.",
        "Đánh giá calibration/Brier score, recall@top-K, precision@top-K và false-negative critical.",
        "Chạy shadow mode tối thiểu 14 ngày trước khi cân nhắc promote model.",
    ])

    doc.add_heading("Kết luận", level=1)
    add_paragraph(
        doc,
        "Tuần 3 đã hoàn thành việc bổ sung và kết hợp nhiều nguồn dữ liệu, mở rộng từ 33 cột Wazuh raw thành pipeline 53 feature phục vụ ưu tiên lỗ hổng, tạo dataset thử nghiệm đủ P1–P4, huấn luyện năm model và kiểm tra inference gần thời gian thực. Logistic Regression đang là baseline tốt nhất trên tập mô phỏng với macro-F1 0,8105 và P1 recall 0,8267. Tuy nhiên kết quả chỉ xác nhận kiến trúc và pipeline; chưa đủ để sử dụng thực tế do 70% dữ liệu sinh bằng code, 30% dữ liệu lab còn hạn chế và chưa có nhãn analyst. Hướng tiếp theo là tăng số máy ảo/trường hợp, lưu snapshot liên tục, thu feedback thật và triển khai shadow mode có khả năng cập nhật dataset/model theo version một cách nhanh, an toàn và có thể rollback."
    )

    doc.add_heading("Tài liệu và artifact nội bộ sử dụng", level=1)
    add_bullets(doc, [
        "data/processed/vulnerability_training_20260717T055931Z.parquet",
        "data/processed/vulnerability_synthetic_20260717T055931Z.parquet",
        "reports/vulnerability/synthetic_dataset_20260717T055931Z.json",
        "reports/vulnerability-synthetic/20260727T101957Z/metrics.json",
        "reports/vulnerability-synthetic/20260727T101957Z/metadata.json",
        "models/vulnerability-synthetic/20260727T101957Z/model.joblib",
        "training/vulnerability_dataset.py, training/synthetic_vulnerability_dataset.py và training/train_vulnerability.py",
    ])
    doc.save(WEEK3)


def main() -> None:
    build_week2()
    build_week3()
    print(WEEK2)
    print(WEEK3)


if __name__ == "__main__":
    main()
