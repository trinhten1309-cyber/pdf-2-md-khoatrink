"""Làm sạch trang scan trước OCR."""
import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")


def _text_image(angle):
    img = np.full((600, 800, 3), 255, np.uint8)
    for i in range(12):
        cv2.putText(img, "Revenue recognised over time 1,250", (40, 60 + 42 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                    (0, 0, 0), 2)
    m = cv2.getRotationMatrix2D((400, 300), angle, 1)
    return cv2.warpAffine(img, m, (800, 600), borderValue=(255, 255, 255))


def test_deskew_finds_the_rotation():
    from pdf2md.scanprep import deskew_angle

    for a in (-2.0, 1.3):
        gray = cv2.cvtColor(_text_image(a), cv2.COLOR_RGB2GRAY)
        assert abs(deskew_angle(gray) + a) <= 0.25


def test_prepare_scan_pdf_keeps_page_count_and_size(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    pytest.importorskip("pypdfium2")
    from pdf2md.scanprep import prepare_scan_pdf

    src = pymupdf.open()
    t = src.new_page(width=400, height=300)
    t.insert_text((40, 60), "A text page stays as it is.")
    s = src.new_page(width=400, height=300)
    ok, buf = cv2.imencode(".png", _text_image(1.5))
    s.insert_image(s.rect, stream=buf.tobytes())
    pdf, out = tmp_path / "in.pdf", tmp_path / "clean.pdf"
    src.save(pdf)
    info = prepare_scan_pdf(pdf, [1], out, dpi=150)
    d = pymupdf.open(out)
    assert len(d) == 2 and info["pages"] == 1 and abs(info["rotated"][2] + 1.5) <= 0.25
    assert [round(p.rect.width) for p in d] == [400, 400] and "stays" in d[0].get_text()


def test_cv_clone_traces_boxes_and_arrow_and_places_ocr_text():
    from pdf2md.figures.cvclone import cv_clone_svg

    img = np.full((300, 500, 3), 255, np.uint8)
    cv2.rectangle(img, (20, 20), (200, 80), (250, 220, 120), -1)     # khung vàng
    cv2.rectangle(img, (300, 20), (480, 80), (200, 200, 200), -1)    # khung xám
    tri = np.array([[230, 40], [270, 50], [230, 60]], np.int32)
    cv2.fillPoly(img, [tri], (120, 120, 120))                        # mũi tên
    cv2.putText(img, "Yes", (60, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
    lines = [{"bbox": (55, 40, 110, 65), "text": "Yes"}, {"bbox": (330, 40, 450, 65), "text": "IFRS 15", "low": True}]
    svg = cv_clone_svg(img, lines)
    assert svg.count("<path") >= 3 and ">Yes<" in svg and ">IFRS 15<" in svg
    assert 'fill="#fff3a0"' in svg  # dòng OCR kém tin cậy được tô


def test_clone_scan_page_finds_box_diagram_and_keeps_headings_out():
    from pdf2md.figures.cvclone import clone_scan_page

    img = np.full((800, 1200, 3), 255, np.uint8)
    lines = [{"bbox": (60, 40, 400, 80), "text": "2. Warranties"}]
    for r in range(3):
        y = 200 + r * 150
        cv2.rectangle(img, (60, y), (400, y + 80), (250, 220, 120), -1)
        cv2.rectangle(img, (500, y), (840, y + 80), (220, 220, 220), -1)
        lines += [{"bbox": (100, y + 25, 300, y + 55), "text": f"Left {r}"},
                  {"bbox": (540, y + 25, 760, y + 55), "text": f"Right {r}"}]
    r = clone_scan_page(img, lines, headings={"2warranties", "left0"})
    assert r is not None and r["region"][1] > 150
    assert ">Left 0<" in r["html"] and ">Right 2<" in r["html"] and "Warranties" not in r["html"]
    # "Left 0" là nhãn ô mà engine coi là tiêu đề ("#### 1 Operating", p869): vẫn ở trong sơ đồ
    plain = np.full((800, 1200, 3), 255, np.uint8)
    assert clone_scan_page(plain, [{"bbox": (60, 200, 800, 230), "text": "Just a paragraph of text"}]) is None
