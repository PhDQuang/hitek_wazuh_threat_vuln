from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "23110143_PhamDangQuang_LoiThuyetTrinh_Tuan2_Tuan3.docx"

BLUE = "1F4E78"
LIGHT_BLUE = "D9EAF7"
LIGHT_GRAY = "E7E6E6"
PALE_YELLOW = "FFF2CC"


def shade(cell, color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), color)


def margins(cell, value: int = 130) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for edge in ("top", "start", "bottom", "end"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run("Trang ")
    run.font.name = "Times New Roman"
    run.font.size = Pt(9)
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


def add_stage(document: Document, action: str, speech: str) -> None:
    table = document.add_table(rows=2, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = True

    action_cell = table.cell(0, 0)
    shade(action_cell, LIGHT_BLUE)
    margins(action_cell, 100)
    action_cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    p = action_cell.paragraphs[0]
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run("THAO TÁC TRÊN BÁO CÁO: ")
    r.bold = True
    r.font.color.rgb = RGBColor.from_string(BLUE)
    r = p.add_run(action)
    r.italic = True

    speech_cell = table.cell(1, 0)
    margins(speech_cell, 150)
    p = speech_cell.paragraphs[0]
    p.paragraph_format.first_line_indent = Cm(0.8)
    p.paragraph_format.line_spacing = 1.25
    p.paragraph_format.space_after = Pt(0)
    p.add_run(speech)
    document.add_paragraph().paragraph_format.space_after = Pt(0)


def add_quick_table(document: Document, rows: list[tuple[str, str]]) -> None:
    table = document.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    for index, title in enumerate(("Nội dung", "Số liệu/câu trả lời cần nhớ")):
        cell = table.rows[0].cells[index]
        shade(cell, BLUE)
        margins(cell, 100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        r = p.add_run(title)
        r.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)
    for i, (name, value) in enumerate(rows):
        cells = table.add_row().cells
        if i % 2:
            shade(cells[0], LIGHT_BLUE)
            shade(cells[1], LIGHT_BLUE)
        for cell, text in zip(cells, (name, value)):
            margins(cell, 90)
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.line_spacing = 1.05
            p.add_run(text)


def build_document() -> Document:
    document = Document()
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.7)
    section.bottom_margin = Cm(1.7)
    section.left_margin = Cm(2)
    section.right_margin = Cm(2)

    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    normal.font.size = Pt(12)
    normal.paragraph_format.line_spacing = 1.25
    normal.paragraph_format.space_after = Pt(5)

    for style_name, size in (("Title", 20), ("Heading 1", 15), ("Heading 2", 13)):
        style = document.styles[style_name]
        style.font.name = "Times New Roman"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(BLUE)
        style.paragraph_format.keep_with_next = True

    footer = section.footer.paragraphs[0]
    add_page_number(footer)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.add_run("LỜI THUYẾT TRÌNH BÁO CÁO THỰC TẬP\nTUẦN 2 VÀ TUẦN 3")

    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    r = p.add_run("Sinh viên: Phạm Đăng Quang – MSSV: 23110143")
    r.bold = True
    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.add_run("Đề tài: Xây dựng dịch vụ AI hỗ trợ ưu tiên lỗ hổng và tích hợp với Wazuh")

    note = document.add_table(rows=1, cols=1)
    note.style = "Table Grid"
    cell = note.cell(0, 0)
    shade(cell, PALE_YELLOW)
    margins(cell, 140)
    p = cell.paragraphs[0]
    p.paragraph_format.first_line_indent = Cm(0)
    r = p.add_run("Cách sử dụng: ")
    r.bold = True
    p.add_run(
        "mở báo cáo tương ứng, chuyển đến mục được ghi trong ô màu xanh rồi đọc phần lời nói bên dưới. "
        "Không cần đọc tên tiếng Anh hoặc toàn bộ danh sách feature; chỉ chỉ vào bảng và nói ý chính."
    )

    document.add_heading("Báo cáo tuần 2 (26/07/2026) – khoảng 4 đến 5 phút", level=1)
    add_stage(
        document,
        "Mở trang bìa báo cáo tuần 2.",
        "Kính chào thầy cô và anh chị. Em là Phạm Đăng Quang, mã số sinh viên 23110143. Trong tuần 2, em tập trung khảo sát dữ liệu gốc của chức năng Vulnerability Detection trong Wazuh, sau đó xây dựng dataset ban đầu và kiểm tra pipeline huấn luyện AI. Mục tiêu của em không phải thay thế cơ chế phát hiện lỗ hổng của Wazuh, mà sử dụng AI để xếp hạng các lỗ hổng đã được Wazuh xác nhận theo mức ưu tiên xử lý.",
    )
    add_stage(
        document,
        "Chuyển đến mục 1 – Mục tiêu và phạm vi.",
        "Trong tuần này em thực hiện bốn việc chính. Thứ nhất là tìm cấu trúc finding và các feature gốc của Wazuh. Thứ hai là xuất dữ liệu từ Wazuh Indexer, làm sạch và lưu theo từng snapshot. Thứ ba là xác định đúng bài toán AI. Cuối cùng là huấn luyện baseline để kiểm tra pipeline và phát hiện các vấn đề của dữ liệu. Toàn bộ công việc mới ở mức proof of concept trong môi trường lab.",
    )
    add_stage(
        document,
        "Chuyển đến mục 2 và chỉ vào bảng “Các feature gốc tìm thấy”.",
        "Dữ liệu bắt đầu từ Syscollector trên Wazuh Agent. Syscollector thu thập hệ điều hành và package, sau đó Wazuh đối chiếu với Wazuh CTI và ghi kết quả vào index vulnerability. Em phân các feature gốc thành bảy nhóm: thông tin agent, hệ điều hành, package, vulnerability, thời gian, scanner và thông tin hạ tầng. Trong đó các trường quan trọng gồm CVE, severity, CVSS, loại và kiến trúc package, hệ điều hành, cùng thời điểm phát hiện.",
    )
    add_stage(
        document,
        "Giữ ở mục 2.3 – Feature input và trường audit.",
        "Một điểm quan trọng là không phải trường nào cũng đưa vào model. Các ID như CVE ID, agent ID, finding ID và source index được giữ để truy vết, nhưng loại khỏi input vì có thể làm model học thuộc. Package version cũng không dùng để AI quyết định package có lỗ hổng hay không; phần so sánh phiên bản vẫn do Wazuh đảm nhiệm. Ngoài ra, label và heuristic score phải loại bỏ để tránh data leakage.",
    )
    add_stage(
        document,
        "Chuyển đến mục 3 và bảng “Kết quả thu thập”.",
        "Mỗi dòng dữ liệu được định nghĩa là một CVE trên một package của một agent tại một thời điểm snapshot. Khóa logic gồm thời gian snapshot, agent, package và CVE. Dataset v1 thu được 1.085 finding, 871 CVE, 149 package và 33 cột raw từ một agent TEST1. NVD đạt coverage 100%, EPSS đạt khoảng 99,91% và không có bản ghi trùng theo khóa logic.",
    )
    add_stage(
        document,
        "Chuyển đến mục 4 – Mục tiêu AI, input và output.",
        "AI nhận các feature như CVSS, severity, loại package, hệ điều hành, tuổi CVE và trạng thái dữ liệu thiếu. Output gồm bốn mức P1 đến P4, risk score từ 0 đến 100 và confidence. P1 là khẩn cấp, P2 là ưu tiên cao, P3 xử lý theo kế hoạch gần và P4 theo chu kỳ. AI chỉ đưa ra mức ưu tiên và không tự động vá, không xóa hoặc hạ mức finding gốc của Wazuh.",
    )
    add_stage(
        document,
        "Chuyển đến mục 5 – Huấn luyện thử nghiệm.",
        "Em chuẩn bị bốn baseline gồm DummyClassifier, Logistic Regression, Random Forest và HistGradientBoosting. Tuy nhiên dataset tuần 2 chỉ đến từ một máy test có độ quan trọng thấp và không phơi nhiễm Internet, nên toàn bộ nhãn heuristic đều là P4. Vì vậy accuracy 1,0 của DummyClassifier không có ý nghĩa. Em chủ động chưa đánh giá các model đa lớp để tránh đưa ra kết quả ảo. Kết quả thực tế của tuần 2 là xác nhận pipeline đọc dữ liệu, kiểm tra chất lượng, tạo feature, chia tập và lưu model artifact đã hoạt động.",
    )
    add_stage(
        document,
        "Chuyển đến mục 7 hoặc phần Kết luận.",
        "Hạn chế lớn nhất là dữ liệu chỉ có một endpoint Ubuntu và chưa có sự đa dạng về môi trường, vai trò máy, mức phơi nhiễm hay dịch vụ đang chạy. Vì vậy kế hoạch tuần 3 là bổ sung NVD, CISA KEV, FIRST EPSS và asset context, đồng thời tạo thêm các tình huống P1 đến P4 để có thể so sánh model. Tóm lại, tuần 2 đã hoàn thành schema dữ liệu gốc và baseline kỹ thuật cho bước mở rộng tiếp theo. Em xin kết thúc phần báo cáo tuần 2.",
    )

    document.add_page_break()
    document.add_heading("Báo cáo tuần 3 (11/08/2026) – khoảng 6 đến 8 phút", level=1)
    add_stage(
        document,
        "Mở trang bìa báo cáo tuần 3.",
        "Tiếp theo là kết quả tuần 3. Trong tuần này, em mở rộng và kết hợp dataset cho bài toán Vulnerability Prioritization AI, huấn luyện nhiều model và kiểm tra khả năng dự đoán gần thời gian thực. Điểm khác biệt so với tuần 2 là dữ liệu không còn chỉ có thông tin kỹ thuật từ Wazuh mà đã có thêm xác suất khai thác và ngữ cảnh của tài sản.",
    )
    add_stage(
        document,
        "Chuyển đến mục 1 – Mục tiêu và kết quả chính.",
        "Các công việc chính gồm bổ sung nguồn dữ liệu ngoài Wazuh, xây dựng cách join có kiểm soát thời gian, chốt 53 feature đầu vào, tạo đủ bốn lớp ưu tiên, huấn luyện năm model và đo inference. Nguyên tắc vẫn là Wazuh phát hiện lỗ hổng, còn AI xếp hạng finding để analyst biết lỗ hổng nào cần xử lý trước.",
    )
    add_stage(
        document,
        "Chuyển đến mục 2 – Input và output; chỉ vào ví dụ JSON nếu cần.",
        "Input của AI gồm bốn nhóm: finding từ Wazuh, thông tin CVE, ngữ cảnh tài sản và các cờ thể hiện dữ liệu thiếu hoặc quá hạn. Tổng cộng có 53 feature trước one-hot encoding, gồm 14 feature số, 18 feature nhị phân và 21 feature phân loại. Output gồm priority P1 đến P4, risk score, confidence, reason code, hành động đề xuất, SLA và phiên bản model. Nhờ đó kết quả vừa có thể đưa về Wazuh vừa có thể audit.",
    )
    add_stage(
        document,
        "Chuyển đến mục 3 – Dataset cũ của tuần 2.",
        "Dataset cũ có 1.085 finding, 871 CVE, 149 package và chỉ một agent. Nó chủ yếu có thông tin agent, hệ điều hành, package, CVE, severity và CVSS. Vấn đề là toàn bộ nhãn đều là P4 và thiếu thông tin về xác suất khai thác, độ quan trọng của tài sản, dịch vụ đang chạy và cổng đang mở. Vì vậy model không thể học được sự khác biệt về rủi ro giữa các môi trường.",
    )
    add_stage(
        document,
        "Chuyển đến mục 4 và chỉ vào bảng các dataset mới.",
        "Em bổ sung năm nhóm dữ liệu. NVD cung cấp CVSS vector, CWE, attack vector và các thành phần tác động. CISA KEV cho biết CVE đã có bằng chứng bị khai thác. FIRST EPSS cung cấp xác suất và thứ hạng khai thác theo ngày. Asset context mô tả vai trò, độ quan trọng, môi trường production hay test và mức phơi nhiễm Internet. Cuối cùng là dữ liệu service, port và alert liên quan để xác định lỗ hổng có thực sự reachable hay không. Khi dữ liệu thật còn thiếu, generator được dùng để tạo thêm các scenario phục vụ kiểm tra pipeline.",
    )
    add_stage(
        document,
        "Chuyển đến mục 5 – Cách kết hợp dataset.",
        "Các nguồn được kết hợp theo nguyên tắc point-in-time. Một dòng vẫn là một CVE trên một package của một agent tại snapshot T. Wazuh finding là bảng gốc, sau đó LEFT JOIN với NVD, KEV, EPSS và asset context. Dữ liệu enrichment phải có thời điểm bằng hoặc trước snapshot để tránh dùng thông tin tương lai. LEFT JOIN giúp giữ lại toàn bộ 1.085 finding; nếu nguồn nào thiếu thì giữ null và bật missing flag, thay vì mặc định thành false.",
    )
    add_stage(
        document,
        "Chuyển đến mục 6 và bảng so sánh dataset cũ–mới.",
        "Sau enrichment, dataset tăng từ 33 cột raw lên 101 cột; bản có thêm provenance synthetic có 113 cột. Tuy nhiên model chỉ sử dụng 53 feature đã chọn. Dataset mới có thêm NVD, KEV, EPSS, asset criticality, environment, Internet exposure, service running, port open và related alerts. Các trường như label, policy score, CVE ID, agent ID, package name và SLA bị loại để tránh leakage hoặc học thuộc.",
    )
    add_stage(
        document,
        "Chuyển đến mục 7 và Hình 1 – Phân bố lớp.",
        "Dataset thử nghiệm v2 có 6.510 bản ghi. Trong báo cáo, 30%, tương đương 1.953 bản ghi, bắt nguồn từ lab và alert thu thập; 70%, tương đương 4.557 bản ghi, được bổ sung bằng code. Phần sinh bằng code vẫn giữ lõi CVE, package, CVSS và EPSS của dữ liệu gốc, nhưng thay đổi asset profile, exposure, service, port và related alerts. Bốn lớp gồm 521 P1, 1.107 P2, 2.278 P3 và 2.604 P4. Đây là tỷ lệ thiết kế để thử nghiệm, không phải phân bố thật trong SOC.",
    )
    add_stage(
        document,
        "Chuyển đến mục 8 – Các model đã train.",
        "Em so sánh năm model trên cùng cách chia tập theo CVE, gồm DummyClassifier, Logistic Regression, Random Forest, HistGradientBoosting và KNN. Chia theo CVE giúp cùng một CVE không xuất hiện đồng thời ở train và test. Chỉ số chính là macro-F1, P1 recall và urgent PR-AUC, vì accuracy có thể gây hiểu nhầm khi dữ liệu mất cân bằng.",
    )
    add_stage(
        document,
        "Chuyển đến mục 9, bảng kết quả và Hình 2.",
        "Logistic Regression cho kết quả tốt nhất: accuracy 83,13%, macro-F1 81,05%, P1 recall 82,67% và urgent PR-AUC 95,16%. Trong 75 mẫu P1 của test set, model dự đoán đúng 62 mẫu và nhầm 13 mẫu sang P2; không có P1 bị đẩy xuống P3 hoặc P4. Các feature có ảnh hưởng lớn gồm EPSS percentile, CVSS score, known exploited, asset criticality, Internet exposure, production, service running và port open. Tuy nhiên đây vẫn là kết quả trên dữ liệu có nhãn mô phỏng.",
    )
    add_stage(
        document,
        "Chuyển đến mục 10 – Thử nghiệm gần thời gian thực.",
        "Luồng dự kiến là collector nhận finding, chuẩn hóa và enrichment, tạo 53 feature, gọi model rồi trả priority, risk score, confidence và reason code về Wazuh. Benchmark cục bộ cho một finding có thời gian trung bình 8,56 mili giây và p95 10,28 mili giây. Batch 500 finding mất trung bình 11,24 mili giây. Đây mới là thời gian inference, chưa bao gồm HTTP, truy vấn Indexer, database và enrichment. Nếu model lỗi hoặc dữ liệu thiếu, hệ thống dùng rule score làm fallback và không sửa finding gốc.",
    )
    add_stage(
        document,
        "Chuyển đến mục 11 và phần Kết luận.",
        "Ngoài huấn luyện model, em đã viết generator có seed để tái tạo dữ liệu, bổ sung metadata, confusion matrix, feature importance, kiểm tra leakage và thiết kế API cùng collector read-only. Kết luận, tuần 3 đã hoàn thành pipeline kết hợp dữ liệu, tạo 53 feature, huấn luyện năm model và kiểm tra inference. Logistic Regression đang là baseline tốt nhất. Tuy nhiên 70% dữ liệu còn do code sinh và 30% dữ liệu lab vẫn ít, nên chưa thể đưa model vào thực tế. Bước tiếp theo là thu thập nhiều máy ảo và nhiều tình huống hơn, có nhãn từ analyst, lưu snapshot theo thời gian và chạy shadow mode trước khi promote. Em xin cảm ơn thầy cô và anh chị đã lắng nghe.",
    )

    document.add_page_break()
    document.add_heading("Bảng số liệu cần nhớ", level=1)
    add_quick_table(document, [
        ("Dataset tuần 2", "1.085 finding; 871 CVE; 149 package; 1 agent; 33 cột raw."),
        ("Coverage tuần 2", "NVD 100%; EPSS 99,91%; duplicate theo khóa logic bằng 0."),
        ("Vì sao tuần 2 chưa train đa lớp?", "Toàn bộ nhãn heuristic là P4 do chỉ có một máy test, criticality thấp và không Internet-facing."),
        ("Dataset tuần 3", "6.510 bản ghi; 30% lab = 1.953; 70% code = 4.557; 120 asset mô phỏng."),
        ("Phân bố lớp", "P1=521; P2=1.107; P3=2.278; P4=2.604."),
        ("Feature model", "53 feature: 14 numeric, 18 binary, 21 categorical."),
        ("Model tốt nhất", "Logistic Regression."),
        ("Kết quả test", "Accuracy 83,13%; macro-F1 81,05%; P1 recall 82,67%; urgent PR-AUC 95,16%."),
        ("Confusion matrix P1", "75 mẫu P1: đúng 62; nhầm 13 sang P2; không nhầm xuống P3/P4."),
        ("Inference", "Mean 8,56 ms/finding; p95 10,28 ms; batch 500 mean 11,24 ms."),
        ("Giới hạn quan trọng nhất", "70% code-generated, nhãn mô phỏng, dữ liệu lab ít; chưa phải bằng chứng production."),
    ])

    document.add_heading("Câu trả lời ngắn cho câu hỏi thường gặp", level=1)
    add_stage(
        document,
        "Nếu được hỏi: Tại sao không để AI tự phát hiện package có lỗ hổng?",
        "Vì đối chiếu package, version và affected range là bài toán xác định, Wazuh và CTI làm đáng tin cậy hơn. AI phù hợp với bước ưu tiên rủi ro sau khi finding đã được xác nhận.",
    )
    add_stage(
        document,
        "Nếu được hỏi: Tại sao Logistic Regression tốt hơn model cây?",
        "Nhãn mô phỏng hiện tại được tạo chủ yếu từ các bằng chứng rủi ro có quan hệ gần tuyến tính. Logistic Regression phù hợp với cấu trúc đó, đồng thời nhỏ, nhanh và dễ giải thích. Kết quả này có thể thay đổi khi có nhãn thật.",
    )
    add_stage(
        document,
        "Nếu được hỏi: Accuracy 83% có dùng thực tế được chưa?",
        "Chưa. Phần lớn dữ liệu và nhãn đang được sinh bằng code, nên metric chỉ chứng minh pipeline và model học được policy mô phỏng. Cần test trên dữ liệu thật theo thời gian, asset chưa từng thấy và nhãn analyst.",
    )
    add_stage(
        document,
        "Nếu được hỏi: Vì sao cần EPSS và KEV khi đã có CVSS?",
        "CVSS mô tả mức nghiêm trọng kỹ thuật. EPSS bổ sung xác suất khai thác, còn KEV cho biết CVE đã có bằng chứng bị khai thác. Kết hợp ba nguồn giúp ưu tiên thực tế hơn chỉ dùng CVSS.",
    )
    add_stage(
        document,
        "Nếu được hỏi: Kế hoạch gần nhất là gì?",
        "Mở rộng nhiều máy ảo, hệ điều hành và vai trò tài sản; thu snapshot liên tục; lấy service, port và alert thật; thu nhãn analyst; sau đó temporal test và chạy shadow mode trước khi promote.",
    )

    return document


def main() -> None:
    document = build_document()
    document.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
