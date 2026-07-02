from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "backend" / "tests" / "fixtures"
OUTPUT_DIR = ROOT / "examples" / "pdf"


CASES = [
    {
        "source": FIXTURE_DIR / "realistic_cdm_high_risk.txt",
        "target": OUTPUT_DIR / "cdm_high_risk_operational_case.pdf",
        "title": "CDM High Risk Operational Case",
        "subtitle": "No TLE included. SGP4 should be skipped unless user provides orbit data.",
    },
    {
        "source": FIXTURE_DIR / "realistic_cdm_low_quality_multisource.txt",
        "target": OUTPUT_DIR / "cdm_low_quality_missing_probability_case.pdf",
        "title": "CDM Low Quality OCR Case",
        "subtitle": "Collision probability is missing. System should return data-insufficient guidance.",
    },
    {
        "source": FIXTURE_DIR / "sgp4_consistent_reference_case.txt",
        "target": OUTPUT_DIR / "cdm_sgp4_consistent_reference_case.pdf",
        "title": "CDM SGP4 Consistency Reference",
        "subtitle": "Synthetic reference with same-state TLEs. For SGP4 pipeline sanity checks only.",
    },
]


def draw_pdf(source: Path, target: Path, title: str, subtitle: str) -> None:
    text = source.read_text(encoding="utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(target), pagesize=A4)
    width, height = A4
    margin_x = 18 * mm
    y = height - 18 * mm

    def header(page: int) -> None:
        nonlocal y
        pdf.setFont("Helvetica-Bold", 15)
        pdf.drawString(margin_x, y, title)
        y -= 7 * mm
        pdf.setFont("Helvetica", 9)
        pdf.drawString(margin_x, y, subtitle)
        y -= 6 * mm
        pdf.setStrokeColorRGB(0.25, 0.32, 0.38)
        pdf.line(margin_x, y, width - margin_x, y)
        y -= 6 * mm
        pdf.setFont("Courier", 8.5)
        pdf.drawRightString(width - margin_x, 10 * mm, f"page {page}")

    page = 1
    header(page)
    pdf.setFont("Courier", 8.5)
    for raw_line in text.splitlines():
        line = raw_line.encode("ascii", errors="replace").decode("ascii")
        while len(line) > 94:
            chunk = line[:94]
            pdf.drawString(margin_x, y, chunk)
            y -= 4.3 * mm
            line = "  " + line[94:]
            if y < 18 * mm:
                pdf.showPage()
                page += 1
                y = height - 18 * mm
                header(page)
        pdf.drawString(margin_x, y, line)
        y -= 4.3 * mm
        if y < 18 * mm:
            pdf.showPage()
            page += 1
            y = height - 18 * mm
            header(page)
    pdf.save()


def main() -> None:
    for item in CASES:
        draw_pdf(item["source"], item["target"], item["title"], item["subtitle"])


if __name__ == "__main__":
    main()
