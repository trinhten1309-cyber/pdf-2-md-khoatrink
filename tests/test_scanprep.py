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
