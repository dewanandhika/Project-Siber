"""Executive PDF Report generator for CEID."""
import io
from datetime import datetime, timezone, timedelta
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    Image, PageBreak, KeepTogether
)


# ---------- Cyber Command Center palette ----------
BG_DARK = colors.HexColor("#0F172A")
BG_MID = colors.HexColor("#1E293B")
CYAN = colors.HexColor("#06B6D4")
BLUE = colors.HexColor("#3B82F6")
CRIT = colors.HexColor("#EF4444")
HIGH = colors.HexColor("#F97316")
MED = colors.HexColor("#EAB308")
LOW = colors.HexColor("#3B82F6")
TEXT_LIGHT = colors.HexColor("#F8FAFC")
TEXT_MID = colors.HexColor("#CBD5E1")
TEXT_MUTED = colors.HexColor("#94A3B8")
BORDER = colors.HexColor("#334155")

SEV_COLORS = {"Critical": "#EF4444", "High": "#F97316", "Medium": "#EAB308", "Low": "#3B82F6"}


def _chart_style():
    plt.style.use("dark_background")
    plt.rcParams.update({
        "figure.facecolor": "#0F172A",
        "axes.facecolor": "#0F172A",
        "axes.edgecolor": "#334155",
        "axes.labelcolor": "#CBD5E1",
        "xtick.color": "#94A3B8",
        "ytick.color": "#94A3B8",
        "grid.color": "#1E293B",
        "text.color": "#F8FAFC",
        "font.family": "DejaVu Sans",
        "font.size": 9,
    })


def _trend_chart(trend):
    _chart_style()
    fig, ax = plt.subplots(figsize=(7.2, 2.6), dpi=140)
    dates = [t["date"] for t in trend]
    total = [t["count"] for t in trend]
    crit = [t["critical"] for t in trend]
    ax.fill_between(dates, total, color="#06B6D4", alpha=0.25)
    ax.plot(dates, total, color="#06B6D4", linewidth=2, label="Total")
    ax.fill_between(dates, crit, color="#EF4444", alpha=0.25)
    ax.plot(dates, crit, color="#EF4444", linewidth=2, label="Critical")
    ax.legend(loc="upper left", facecolor="#0F172A", edgecolor="#334155", fontsize=8)
    ax.grid(True, linestyle=":", alpha=0.4)
    ax.tick_params(axis="x", rotation=45, labelsize=7)
    ax.set_ylabel("Insiden")
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return buf


def _category_chart(categories):
    _chart_style()
    fig, ax = plt.subplots(figsize=(3.4, 2.6), dpi=140)
    cats = sorted(categories, key=lambda x: -x["value"])[:8]
    names = [c["name"] for c in cats]
    values = [c["value"] for c in cats]
    palette = ["#06B6D4", "#3B82F6", "#8B5CF6", "#EC4899", "#F97316", "#EAB308", "#22C55E", "#EF4444"]
    ax.barh(range(len(names)), values, color=palette[:len(names)])
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names, fontsize=7)
    ax.invert_yaxis()
    ax.grid(True, axis="x", linestyle=":", alpha=0.4)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return buf


def _severity_chart(severity):
    _chart_style()
    fig, ax = plt.subplots(figsize=(3.4, 2.6), dpi=140)
    names = [s["name"] for s in severity if s["value"] > 0]
    values = [s["value"] for s in severity if s["value"] > 0]
    palette = [SEV_COLORS[n] for n in names]
    if not values:
        values = [1]
        names = ["No data"]
        palette = ["#334155"]
    wedges, _texts, autotexts = ax.pie(
        values, labels=names, colors=palette, autopct="%1.0f%%",
        startangle=90, wedgeprops={"edgecolor": "#0F172A", "linewidth": 2},
        textprops={"color": "#F8FAFC", "fontsize": 8}
    )
    for t in autotexts:
        t.set_color("#0F172A")
        t.set_fontweight("bold")
        t.set_fontsize(8)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return buf


# ---------- PDF layout ----------
def _draw_page_bg(canvas, doc):
    canvas.saveState()
    w, h = A4
    # Full dark background
    canvas.setFillColor(BG_DARK)
    canvas.rect(0, 0, w, h, fill=1, stroke=0)
    # Top accent bar
    canvas.setFillColor(CYAN)
    canvas.rect(0, h - 4, w, 4, fill=1, stroke=0)
    # Bottom accent bar
    canvas.setFillColor(BLUE)
    canvas.rect(0, 0, w, 3, fill=1, stroke=0)
    # Footer text
    canvas.setFillColor(TEXT_MUTED)
    canvas.setFont("Helvetica", 7)
    canvas.drawString(1.5 * cm, 1 * cm, "CEID · Cyber Executive Intelligence Dashboard · CLASSIFIED")
    canvas.drawRightString(w - 1.5 * cm, 1 * cm, f"Halaman {canvas.getPageNumber()}")
    canvas.setFillColor(CYAN)
    canvas.setFont("Helvetica-Bold", 7)
    canvas.drawString(1.5 * cm, h - 1.6 * cm, "// CEID EXECUTIVE REPORT")
    canvas.drawRightString(w - 1.5 * cm, h - 1.6 * cm, datetime.now(timezone.utc).strftime("%d %b %Y").upper())
    canvas.restoreState()


def _styles():
    styles = getSampleStyleSheet()
    return {
        "h1": ParagraphStyle("h1", parent=styles["Heading1"],
            fontName="Helvetica-Bold", fontSize=22, textColor=TEXT_LIGHT,
            spaceAfter=6, leading=26),
        "h2": ParagraphStyle("h2", parent=styles["Heading2"],
            fontName="Helvetica-Bold", fontSize=12, textColor=CYAN,
            spaceBefore=14, spaceAfter=6, leading=15),
        "overline": ParagraphStyle("overline", parent=styles["Normal"],
            fontName="Helvetica-Bold", fontSize=8, textColor=CYAN,
            spaceAfter=2, leading=10),
        "body": ParagraphStyle("body", parent=styles["Normal"],
            fontName="Helvetica", fontSize=9.5, textColor=TEXT_MID,
            leading=14, alignment=TA_JUSTIFY, spaceAfter=6),
        "small": ParagraphStyle("small", parent=styles["Normal"],
            fontName="Helvetica", fontSize=8, textColor=TEXT_MUTED,
            leading=11),
        "meta": ParagraphStyle("meta", parent=styles["Normal"],
            fontName="Helvetica-Bold", fontSize=8, textColor=CYAN,
            leading=10),
    }


def _stat_card(label, value, tone=CYAN):
    """Return a table representing a single stat card."""
    tone_hex = "#" + tone.hexval()[2:]
    label_para = Paragraph(f'<font color="#94A3B8" size="7"><b>{label.upper()}</b></font>', getSampleStyleSheet()["Normal"])
    value_para = Paragraph(f'<font color="{tone_hex}" size="22"><b>{value}</b></font>', getSampleStyleSheet()["Normal"])
    tbl = Table([[label_para], [value_para]], colWidths=[3.9 * cm], rowHeights=[0.6 * cm, 1.3 * cm])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BG_MID),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, BORDER),
        ("BOX", (0, 0), (-1, -1), 1, tone),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return tbl


def _build_recommendations(stats, incidents):
    recs = []
    if stats["critical"] > 0:
        recs.append(
            f"Terdapat <b>{stats['critical']} ancaman critical aktif</b>. Direkomendasikan pembentukan gugus tugas khusus dan eskalasi ke tingkat operasional dalam 24 jam ke depan."
        )
    top_cat = max(stats["categories"], key=lambda c: c["value"]) if stats["categories"] else None
    if top_cat:
        recs.append(
            f"Kategori <b>{top_cat['name']}</b> mendominasi laporan periode ini ({top_cat['value']} kasus). Perkuat literasi publik, monitoring kanal digital, dan kolaborasi dengan platform terkait."
        )
    if stats["regions"]:
        top_reg = stats["regions"][0]
        recs.append(
            f"Konsentrasi tertinggi berada di <b>{top_reg['name']}</b> ({top_reg['value']} laporan). Lakukan koordinasi dengan aparat keamanan siber wilayah untuk operasi cegah dan tangkal."
        )
    if stats["active"] > stats["resolved"]:
        recs.append(
            f"Backlog kasus aktif ({stats['active']}) melebihi kasus terselesaikan ({stats['resolved']}). Tingkatkan kapasitas analyst dan optimalkan alur triase insiden."
        )
    if not recs:
        recs.append("Situasi siber pada periode ini terkendali. Pertahankan pemantauan berkelanjutan dan pemutakhiran playbook respons.")
    return recs


def build_executive_pdf(stats: dict, incidents: list, alerts: list,
                       start_date: datetime, end_date: datetime,
                       requester_name: str = "Executive") -> bytes:
    """Build a branded executive PDF report and return bytes."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        topMargin=2.2 * cm, bottomMargin=1.6 * cm,
        leftMargin=1.5 * cm, rightMargin=1.5 * cm,
        title="CEID Executive Cyber Report",
        author="CEID Command Center",
    )
    S = _styles()
    story = []

    # ----- Cover header -----
    story.append(Paragraph('<font color="#06B6D4"><b>// EXECUTIVE CYBER REPORT</b></font>', S["overline"]))
    story.append(Paragraph("Situasi Keamanan Siber", S["h1"]))
    story.append(Paragraph(
        f'<font color="#94A3B8">Periode {start_date.strftime("%d %b %Y")} — {end_date.strftime("%d %b %Y")}  ·  '
        f'Dihasilkan {datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")}</font>',
        S["small"]
    ))
    story.append(Spacer(1, 8))

    # Divider
    div = Table([[""]], colWidths=[18 * cm], rowHeights=[1])
    div.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CYAN)]))
    story.append(div)
    story.append(Spacer(1, 14))

    # ----- Stat cards -----
    cards_row = [
        _stat_card("Total Insiden", stats["total"], CYAN),
        _stat_card("Kasus Aktif", stats["active"], HIGH),
        _stat_card("Kasus Selesai", stats["resolved"], colors.HexColor("#22C55E")),
        _stat_card("Ancaman Kritis", stats["critical"], CRIT),
    ]
    cards_tbl = Table([cards_row], colWidths=[4.4 * cm] * 4)
    cards_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
    story.append(cards_tbl)
    story.append(Spacer(1, 14))

    # ----- 1. Situasi -----
    story.append(Paragraph("1. Ringkasan Situasi Keamanan Siber", S["h2"]))
    resolve_rate = round((stats["resolved"] / stats["total"] * 100)) if stats["total"] else 0
    situasi = (
        f"Selama periode pelaporan, terpantau total <b>{stats['total']} insiden siber</b> dengan "
        f"<b>{stats['critical']} ancaman berklasifikasi Critical</b> dan <b>{stats['active']} kasus aktif</b> dalam penanganan. "
        f"Tingkat penyelesaian mencapai <b>{resolve_rate}%</b>. "
    )
    if alerts:
        situasi += f"Sistem Early Warning mengangkat <b>{len(alerts)} peringatan</b> yang memerlukan atensi pimpinan."
    else:
        situasi += "Tidak ada peringatan Early Warning yang aktif pada saat laporan dibuat."
    story.append(Paragraph(situasi, S["body"]))

    # ----- 2. Ancaman utama (critical/high top 5) -----
    story.append(Paragraph("2. Ancaman Utama", S["h2"]))
    top_incidents = sorted(
        [i for i in incidents if i.get("severity") in ("Critical", "High")],
        key=lambda i: (0 if i["severity"] == "Critical" else 1, i["created_at"]), reverse=False
    )[:6]
    if top_incidents:
        rows = [["#", "Judul", "Kategori", "Severity", "Wilayah", "Status"]]
        for idx, inc in enumerate(top_incidents, 1):
            rows.append([
                str(idx),
                Paragraph(f'<font color="#F8FAFC">{inc["title"][:50]}</font>', S["small"]),
                inc["category"],
                inc["severity"],
                inc["region"],
                inc["status"],
            ])
        tbl = Table(rows, colWidths=[0.8 * cm, 6.5 * cm, 3.2 * cm, 2 * cm, 2.5 * cm, 2.5 * cm])
        style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), BG_MID),
            ("TEXTCOLOR", (0, 0), (-1, 0), CYAN),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
            ("TOPPADDING", (0, 0), (-1, 0), 6),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 1), (-1, -1), 8),
            ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_MID),
            ("BACKGROUND", (0, 1), (-1, -1), BG_DARK),
            ("GRID", (0, 0), (-1, -1), 0.25, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 1), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
        ]
        # Severity color per row
        for idx, inc in enumerate(top_incidents, 1):
            sev_color = colors.HexColor(SEV_COLORS.get(inc["severity"], "#94A3B8"))
            style_cmds.append(("TEXTCOLOR", (3, idx), (3, idx), sev_color))
            style_cmds.append(("FONTNAME", (3, idx), (3, idx), "Helvetica-Bold"))
        tbl.setStyle(TableStyle(style_cmds))
        story.append(tbl)
    else:
        story.append(Paragraph("Tidak ada ancaman berklasifikasi Critical atau High pada periode ini.", S["body"]))

    # ----- 3. Statistik & tren -----
    story.append(Paragraph("3. Statistik & Tren Kejahatan Siber", S["h2"]))
    story.append(Paragraph("Tren serangan siber 14 hari terakhir (Total vs Critical):", S["body"]))
    story.append(Image(_trend_chart(stats["trend"]), width=17 * cm, height=6 * cm))
    story.append(Spacer(1, 8))

    # side-by-side category + severity
    charts_row = Table(
        [[Image(_category_chart(stats["categories"]), width=8 * cm, height=6 * cm),
          Image(_severity_chart(stats["severity"]), width=8 * cm, height=6 * cm)]],
        colWidths=[8.5 * cm, 8.5 * cm]
    )
    charts_row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(charts_row)
    story.append(Paragraph(
        '<font color="#94A3B8">Kiri: Kategori ancaman dominan · Kanan: Distribusi tingkat severity</font>',
        S["small"]
    ))

    # Wilayah tabel
    story.append(Spacer(1, 8))
    story.append(Paragraph("Wilayah dengan Aktivitas Tertinggi:", S["body"]))
    reg_rows = [["Peringkat", "Wilayah", "Jumlah Laporan"]]
    for idx, r in enumerate(stats["regions"][:6], 1):
        reg_rows.append([f"#{idx}", r["name"], str(r["value"])])
    reg_tbl = Table(reg_rows, colWidths=[3 * cm, 8 * cm, 3 * cm])
    reg_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BG_MID),
        ("TEXTCOLOR", (0, 0), (-1, 0), CYAN),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_MID),
        ("BACKGROUND", (0, 1), (-1, -1), BG_DARK),
        ("GRID", (0, 0), (-1, -1), 0.25, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(reg_tbl)

    # ----- 4. Analisa Tren -----
    story.append(PageBreak())
    story.append(Paragraph("4. Analisa Tren", S["h2"]))
    trend_recent = sum(t["count"] for t in stats["trend"][-7:])
    trend_prev = sum(t["count"] for t in stats["trend"][:-7]) or 1
    delta_pct = round(((trend_recent - trend_prev) / trend_prev) * 100)
    direction = "meningkat" if delta_pct > 0 else "menurun" if delta_pct < 0 else "stabil"
    analysis = (
        f"Dalam 7 hari terakhir tercatat <b>{trend_recent} insiden</b> dibandingkan {trend_prev} insiden pada 7 hari sebelumnya "
        f"— aktivitas siber <b>{direction} sebesar {abs(delta_pct)}%</b>. "
    )
    if alerts:
        alert_titles = ", ".join([a["title"] for a in alerts[:3]])
        analysis += f"Peringatan yang memerlukan atensi: <b>{alert_titles}</b>. "

    if stats["platforms"]:
        top_plat = max(stats["platforms"], key=lambda p: p["value"])
        analysis += f"Kanal digital dengan volume laporan tertinggi adalah <b>{top_plat['name']}</b> ({top_plat['value']} kasus)."
    story.append(Paragraph(analysis, S["body"]))

    # ----- 5. Rekomendasi -----
    story.append(Paragraph("5. Rekomendasi Tindakan", S["h2"]))
    for i, rec in enumerate(_build_recommendations(stats, incidents), 1):
        story.append(Paragraph(
            f'<font color="#06B6D4"><b>{i}.</b></font>  {rec}',
            S["body"]
        ))

    # ----- Footer classification -----
    story.append(Spacer(1, 20))
    classification = Table([[Paragraph(
        '<para align="center"><font color="#EF4444"><b>CLASSIFIED — FOR EXECUTIVE BRIEFING ONLY</b></font></para>',
        S["small"]
    )]], colWidths=[17 * cm])
    classification.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, CRIT),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#450A0A")),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(classification)
    story.append(Spacer(1, 8))
    story.append(Paragraph(
        f'<font color="#64748B">Dokumen diperuntukkan bagi: <b>{requester_name}</b>  ·  '
        f'CEID v1.0  ·  Sistem Intelijen Siber Nasional</font>',
        S["small"]
    ))

    doc.build(story, onFirstPage=_draw_page_bg, onLaterPages=_draw_page_bg)
    buf.seek(0)
    return buf.getvalue()
