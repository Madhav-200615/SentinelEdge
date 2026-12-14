"""Report artifact renderers (Phase B4) — JSON, CSV, PDF.

Pure formatting only: these functions never fetch data, never touch the
filesystem, and never invent values. They serialize exactly what the report
service hands them.

CSV columns are kept identical to the existing RAG report convention
(`4_CODE/11_GENERATIVE_AI/rag_engine.py::generate_report`).
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any
from xml.sax.saxutils import escape

CSV_COLUMNS = [
    "frame_id",
    "worker_id",
    "risk_score",
    "risk_level",
    "risk_reasons",
    "hazard_zone_inside",
    "evidence",
]


def render_json_bytes(content: dict) -> bytes:
    return json.dumps(content, indent=2, default=str).encode("utf-8")


def render_csv_bytes(incidents: list[dict]) -> bytes:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(CSV_COLUMNS)
    for inc in incidents:
        hazard = inc.get("hazard_zone") or {}
        writer.writerow([
            inc.get("frame_id", ""),
            inc.get("worker_id", ""),
            inc.get("risk_score") if inc.get("risk_score") is not None else "",
            inc.get("risk_level", ""),
            " | ".join(inc.get("risk_reasons") or []),
            bool(hazard.get("inside", False)) if isinstance(hazard, dict) else False,
            " | ".join(inc.get("evidence") or []),
        ])
    return output.getvalue().encode("utf-8")


def _p(text: Any) -> "Paragraph":  # noqa: F821 - reportlab imported lazily
    from reportlab.platypus import Paragraph
    from reportlab.lib.styles import ParagraphStyle

    style = ParagraphStyle("cell", fontName="Helvetica", fontSize=7, leading=9)
    return Paragraph(escape(str(text if text is not None else "")), style)


def render_pdf_bytes(content: dict, max_rows: int = 500) -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import landscape, letter
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import (
            SimpleDocTemplate,
            Paragraph,
            Spacer,
            Table,
            TableStyle,
        )
    except Exception as exc:  # pragma: no cover - dependency guard
        raise RuntimeError(
            f"PDF generation requires the 'reportlab' package, which is not available: {exc}"
        )

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=0.5 * inch,
        rightMargin=0.5 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.5 * inch,
        title=str(content.get("title", "AI-SENTINEL Report")),
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1b", parent=styles["Heading1"], fontSize=16, spaceAfter=6)
    h2 = ParagraphStyle("h2b", parent=styles["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("bodyb", parent=styles["BodyText"], fontSize=9, leading=12)

    story: list = []
    story.append(Paragraph(escape(str(content.get("title", "AI-SENTINEL Report"))), h1))
    story.append(Paragraph(f"Report ID: {escape(str(content.get('report_id', '')))}", body))
    story.append(Paragraph(f"Generated (UTC): {escape(str(content.get('generated_at', '')))}", body))
    story.append(Paragraph(f"Generator: {escape(str(content.get('generator', '')))}", body))
    story.append(Paragraph(f"Data source: {escape(str(content.get('data_source', '')))}", body))

    filters = content.get("filters") or {}
    story.append(Paragraph(
        "Filters: "
        f"worker_id={escape(str(filters.get('worker_id')))} | "
        f"risk_level={escape(str(filters.get('risk_level')))} | "
        f"video_job_id={escape(str(filters.get('video_job_id')))}",
        body,
    ))
    counts = content.get("counts") or {}
    story.append(Paragraph(f"Total incidents reported: {int(counts.get('total_incidents', 0))}", body))

    # Risk distribution
    dist = counts.get("risk_distribution") or {}
    if dist:
        story.append(Paragraph("Risk distribution", h2))
        data = [["Level", "Count"]] + [[k, str(v)] for k, v in dist.items()]
        t = Table(data, hAlign="LEFT")
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2d3d")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f4f7")]),
        ]))
        story.append(t)

    # Video job association
    video = content.get("video_job")
    if isinstance(video, dict):
        story.append(Paragraph("Linked video-analysis job", h2))
        story.append(Paragraph(
            f"Job: {escape(str(video.get('job_id', '')))} | Status: {escape(str(video.get('status', '')))}",
            body,
        ))
        src = video.get("source") or {}
        if isinstance(src, dict):
            story.append(Paragraph(
                f"Source: {escape(str(src.get('filename') or src.get('video_id') or ''))} "
                f"(type={escape(str(src.get('type', '')))})",
                body,
            ))
        vsum = video.get("summary") or {}
        if isinstance(vsum, dict):
            story.append(Paragraph(
                "Video summary: "
                f"frames_processed={escape(str(vsum.get('frames_processed')))}, "
                f"unique_tracks={escape(str(vsum.get('unique_tracks')))}, "
                f"max_risk_score={escape(str(vsum.get('max_risk_score')))}",
                body,
            ))
        comps = video.get("components") or {}
        if isinstance(comps, dict):
            story.append(Paragraph("Component availability (from the actual job result):", body))
            for name, note in comps.items():
                story.append(Paragraph(f"&bull; {escape(str(name))}: {escape(str(note))}", body))

    # Incidents table
    incidents = content.get("incidents") or []
    story.append(Paragraph(f"Incidents ({len(incidents)})", h2))
    if incidents:
        header = ["Frame", "Worker", "Score", "Level", "Reasons", "Hazard", "Evidence"]
        rows = [header]
        for inc in incidents[:max_rows]:
            hazard = inc.get("hazard_zone") or {}
            rows.append([
                str(inc.get("frame_id", "")),
                str(inc.get("worker_id", "")),
                str(inc.get("risk_score", "")),
                str(inc.get("risk_level", "")),
                _p(" | ".join(inc.get("risk_reasons") or [])),
                "Y" if isinstance(hazard, dict) and hazard.get("inside") else "N",
                _p(" | ".join(inc.get("evidence") or [])),
            ])
        table = Table(
            rows,
            colWidths=[0.6 * inch, 0.7 * inch, 0.6 * inch, 0.8 * inch, 3.2 * inch, 0.7 * inch, 2.0 * inch],
            repeatRows=1,
        )
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2d3d")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(table)
        if len(incidents) > max_rows:
            story.append(Spacer(1, 6))
            story.append(Paragraph(
                f"Table truncated to the first {max_rows} of {len(incidents)} incidents "
                f"(full data available in the JSON/CSV artifacts).",
                body,
            ))
    else:
        story.append(Paragraph("No incidents matched the requested filters.", body))

    limitations = content.get("limitations") or []
    if limitations:
        story.append(Paragraph("Limitations", h2))
        for item in limitations:
            story.append(Paragraph(f"&bull; {escape(str(item))}", body))

    doc.build(story)
    return buffer.getvalue()
