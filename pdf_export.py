"""PDF export for the complete recorded signal history."""
from datetime import datetime
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
)


def build_signal_history_pdf(records):
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=landscape(A4),
        rightMargin=10 * mm, leftMargin=10 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
        title="AI Forex Scanner V2 - Signal History",
        author="AI Forex Scanner V2"
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="SmallCell", parent=styles["BodyText"],
        fontName="Helvetica", fontSize=7, leading=8
    ))
    styles.add(ParagraphStyle(
        name="ReportTitle", parent=styles["Title"],
        alignment=TA_CENTER, textColor=colors.HexColor("#123149")
    ))

    story = [
        Paragraph("AI Forex Scanner V2 — Complete Signal History", styles["ReportTitle"]),
        Paragraph(
            "All recorded BUY/SELL signals, including entry, stop loss, all three take-profit levels and tracked outcome.",
            styles["BodyText"]
        ]),
        Spacer(1, 4 * mm),
        Paragraph(
            "Generated: " + datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
            + " &nbsp;&nbsp; | &nbsp;&nbsp; Total recorded signals: " + str(len(records)),
            styles["BodyText"]
        ),
        Spacer(1, 5 * mm)
    ]

    headers = ["Pair", "Direction", "Signal time (UTC)", "Entry", "Stop loss",
               "TP1", "TP2", "TP3", "Status / outcome", "Exit price", "Provider"]
    data = [[Paragraph("<b>" + h + "</b>", styles["SmallCell"]) for h in headers]]

    for item in records:
        status = item.get("status") or item.get("outcome") or "UNKNOWN"
        values = [
            item.get("pair", ""), item.get("direction", ""),
            item.get("entry_time", ""), item.get("entry_price", ""),
            item.get("stop_loss", ""), item.get("tp1", ""),
            item.get("tp2", ""), item.get("tp3", ""),
            status, item.get("exit_price") if item.get("exit_price") is not None else "—",
            item.get("provider") or "Unknown"
        ]
        data.append([Paragraph(str(value), styles["SmallCell"]) for value in values])

    if not records:
        story.append(Paragraph("No signals have been recorded yet.", styles["BodyText"]))
    else:
        widths = [23*mm, 16*mm, 31*mm, 19*mm, 19*mm, 17*mm, 17*mm, 17*mm, 25*mm, 19*mm, 24*mm]
        table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123149")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B8C7D1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#F0F5F8")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(table)

    story.extend([
        Spacer(1, 5 * mm),
        Paragraph(
            "Note: This report is a historical record of scanner signals, not proof of executed trades. "
            "Entry and SL/TP values are reference levels. OPEN means no tracked exit has been confirmed; "
            "EXPIRED means the tracking window elapsed. Same-candle stop/target ambiguity is recorded "
            "conservatively as STOP_LOSS. Market analysis only — no trades are placed.",
            styles["SmallCell"]
        )
    ])
    document.build(story)
    return buffer.getvalue()
