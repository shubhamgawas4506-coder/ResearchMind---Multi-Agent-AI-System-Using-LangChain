import io
import json
from xml.sax.saxutils import escape


def report_sections(data):

    sections = [
        ("Research Report", data.get("topic", "Untitled")),
        ("Research Mode", data.get("mode", "unknown")),
        (
            "Status",
            "Demonstration - synthetic evidence"
            if data.get("demo")
            else "Completed" if data.get("complete")
            else "Incomplete research"
        ),
        (
            "Verification Notice",
            "Not independently fact-checked. "
            "Quality assessment is heuristic."
        ),
        ("Research Findings", data.get("report") or "Unavailable"),
        ("AI Review", data.get("feedback") or "Unavailable")
    ]

    references = []

    for source in data.get("sources") or []:

        references.append(
            f"[{source.get('id', '')}] "
            f"{source.get('title', '')}\n"
            f"{source.get('url', '')}"
        )

    sections.append(
        ("References", "\n\n".join(references) or "None")
    )

    return sections


def export_markdown(data):

    return "\n\n".join(
        f"## {title}\n\n{content}"
        for title, content in report_sections(data)
    ).encode("utf-8")


def export_json(data):

    return json.dumps(
        data,
        indent=2,
        ensure_ascii=False,
        default=str
    ).encode("utf-8")


def export_docx(data):

    from docx import Document
    from docx.shared import Pt

    document = Document()

    document.add_heading("ResearchMind", 0)

    document.add_paragraph(
        "Intelligent Research System"
    )

    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    for title, content in report_sections(data):

        document.add_heading(title, level=1)
        document.add_paragraph(str(content))

    output = io.BytesIO()

    document.save(output)

    return output.getvalue()


def export_pdf(data):

    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer
    )

    from reportlab.lib.styles import (
        getSampleStyleSheet
    )

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.colors import HexColor

    output = io.BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=45,
        leftMargin=45,
        topMargin=45,
        bottomMargin=45,
        title="ResearchMind Report"
    )

    styles = getSampleStyleSheet()

    styles["Title"].textColor = HexColor("#171717")
    styles["Heading2"].textColor = HexColor("#333333")

    story = [
        Paragraph("ResearchMind", styles["Title"]),
        Paragraph(
            "Intelligent Research System",
            styles["Normal"]
        ),
        Spacer(1, 20)
    ]

    for title, content in report_sections(data):

        story.append(
            Paragraph(escape(title), styles["Heading2"])
        )

        for paragraph in str(content).split("\n"):

            if paragraph.strip():

                story.append(
                    Paragraph(
                        escape(paragraph),
                        styles["BodyText"]
                    )
                )

                story.append(Spacer(1, 5))

        story.append(Spacer(1, 12))

    def footer(canvas, doc):

        canvas.saveState()
        canvas.setFont("Helvetica", 8)

        canvas.drawString(
            45, 25, "ResearchMind | Research Report"
        )

        canvas.drawRightString(
            A4[0] - 45, 25, str(doc.page)
        )

        canvas.restoreState()

    document.build(
        story,
        onFirstPage=footer,
        onLaterPages=footer
    )

    return output.getvalue()


EXPORTERS = {
    "pdf": (
        export_pdf,
        "application/pdf"
    ),
    "docx": (
        export_docx,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ),
    "md": (
        export_markdown,
        "text/markdown"
    ),
    "json": (
        export_json,
        "application/json"
    )
}


def generate_export(data, format):

    if format not in EXPORTERS:
        raise ValueError("Unsupported export format")

    exporter, media_type = EXPORTERS[format]

    return exporter(data), media_type
