from pathlib import Path
from datetime import datetime
from typing import Optional
import re

from src.config import settings


def export_chat_to_pdf(messages: list[dict], title: str = "NetMind Study Session") -> Path:
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
    except ImportError:
        raise RuntimeError("reportlab not installed. Run: pip install reportlab")

    exports_dir = Path(settings.exports_dir)
    exports_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = exports_dir / f"session_{timestamp}.pdf"

    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=2*cm,
        rightMargin=2*cm,
        topMargin=2*cm,
        bottomMargin=2*cm,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "Title",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=6,
    )
    meta_style = ParagraphStyle(
        "Meta",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#64748B"),
        spaceAfter=16,
    )
    user_style = ParagraphStyle(
        "User",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#1E293B"),
        backColor=colors.HexColor("#F1F5F9"),
        leftIndent=10,
        rightIndent=10,
        spaceBefore=8,
        spaceAfter=4,
        borderPadding=8,
    )
    assistant_style = ParagraphStyle(
        "Assistant",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#0F172A"),
        leftIndent=10,
        rightIndent=10,
        spaceBefore=4,
        spaceAfter=8,
    )

    story = [
        Paragraph(title, title_style),
        Paragraph(f"Generated: {datetime.now().strftime('%B %d, %Y %H:%M')}", meta_style),
        HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0")),
        Spacer(1, 12),
    ]

    for msg in messages:
        role = msg.get("role", "")
        content = _sanitize(msg.get("content", ""))
        if role == "human":
            story.append(Paragraph(f"<b>You:</b> {content}", user_style))
        elif role == "assistant":
            story.append(Paragraph(f"<b>NetMind:</b> {content}", assistant_style))
            sources = msg.get("sources", [])
            if sources:
                src_text = "Sources: " + ", ".join(
                    s.get("source", "") for s in sources[:3]
                )
                story.append(Paragraph(src_text, meta_style))
        story.append(Spacer(1, 4))

    doc.build(story)
    return path


def _sanitize(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*(.*?)\*", r"<i>\1</i>", text)
    text = re.sub(r"`(.*?)`", r"<font name='Courier'>\1</font>", text)
    return text
