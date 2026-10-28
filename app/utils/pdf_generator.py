import os
import re
import datetime as _dt
import uuid as _uuid
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch

from app.database import SessionLocal


# ── Helpers ────────────────────────────────────────────────────────

def _load_settings():
    """Load lab settings from DB, env, or fallback defaults."""
    lab_name = "ELVICARE DIAGNOSTIC LABORATORY"
    phone = "Fortis Suites, Upper Hill. 0714442952"
    doctor_name = "Dr. Elijah Sukano"
    doctor_title = "Consultant Pathologist"
    try:
        from app.models.settings import LabSettings
        _db = SessionLocal()
        try:
            row = _db.query(LabSettings).filter(LabSettings.id == "main").first()
            if row:
                lab_name = row.lab_name or lab_name
                phone = row.phone or phone
                doctor_name = row.doctor_name or doctor_name
                doctor_title = row.doctor_title or doctor_title
        finally:
            _db.close()
    except Exception:
        pass
    lab_name = os.getenv("LAB_NAME") or lab_name
    phone = os.getenv("LAB_PHONE") or phone
    doctor_name = os.getenv("DOCTOR_NAME") or doctor_name
    doctor_title = os.getenv("DOCTOR_TITLE") or doctor_title
    return lab_name, phone, doctor_name, doctor_title


def _styles():
    ss = getSampleStyleSheet()
    return {
        "title": ParagraphStyle('Title', parent=ss['Heading1'], fontSize=14, alignment=0, spaceAfter=2),
        "normal": ParagraphStyle('Normal', parent=ss['Normal'], fontSize=9, leading=12),
        "test": ParagraphStyle('Test', parent=ss['Heading2'], fontSize=11, spaceAfter=4),
        "interp": ParagraphStyle('Interp', parent=ss['Normal'], fontSize=8, leading=10,
                                 textColor=colors.HexColor("#333333"), spaceAfter=10),
        "footer": ParagraphStyle('Footer', parent=ss['Normal'], fontSize=7, textColor=colors.gray),
    }


def _header(story, lab_name, phone, styles):
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    logo_path = os.path.join(project_root, "website", "logo.png")

    # DEBUG
    print(f"[DEBUG] __file__ = {__file__}")
    print(f"[DEBUG] project_root = {project_root}")
    print(f"[DEBUG] logo_path = {logo_path}")
    print(f"[DEBUG] logo exists = {os.path.exists(logo_path)}")
    print(f"[DEBUG] cwd = {os.getcwd()}")

    if os.path.exists(logo_path):
        try:
            from PIL import Image as PILImage
            pil_img = PILImage.open(logo_path)
            w, h = pil_img.size
            aspect = w / h if h else 1
            target_h = 0.7 * inch
            target_w = target_h * aspect
            img = Image(logo_path, width=target_w, height=target_h)
            img.hAlign = 'LEFT'
            story.append(img)
        except Exception as e:
            print(f"[WARN] Logo found but failed to load: {e}")
    else:
        print(f"[WARN] Logo not found at {logo_path}")

    story.append(Spacer(1, 5))
    story.append(Paragraph(lab_name.upper(), styles["title"]))
    story.append(Paragraph(phone, styles["normal"]))
    story.append(Spacer(1, 10))


# ── LAB REPORT (clinical — for the doctor) ────────────────────────

def generate_lab_report(patient, invoice, results_data):
    """Clinical lab report. No billing info. For the doctor."""
    os.makedirs("reports", exist_ok=True)
    ts = _dt.datetime.now().strftime("%Y%m%d%H%M%S") + "_" + _uuid.uuid4().hex[:6]
    file_name = f"reports/lab_report_{patient.lab_number}_{ts}.pdf"

    doc = SimpleDocTemplate(
        file_name, pagesize=A4,
        rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30,
    )

    styles = _styles()
    lab_name, phone, doctor_name, doctor_title = _load_settings()
    story = []

    # Header
    _header(story, lab_name, phone, styles)
    story.append(Paragraph("<b>LABORATORY REPORT</b>",
                            ParagraphStyle('ReportTitle', fontSize=12, spaceAfter=10)))

    # Patient info
    date_str = invoice.created_at.strftime('%d %B %Y') if invoice.created_at else "N/A"
    id_num = getattr(patient, 'id_number', None) or "N/A"
    age_val = getattr(patient, 'age', None) or "N/A"
    gender_val = patient.gender or "N/A"

    patient_data = [
        [f"Patient Name: {patient.name}", f"Date: {date_str}"],
        [f"Age: {age_val}  |  Gender: {gender_val}", f"Lab No: {patient.lab_number}"],
        [f"ID No: {id_num}", ""],
    ]
    pt = Table(patient_data, colWidths=[3.8*inch, 3.8*inch])
    pt.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(pt)
    story.append(Spacer(1, 15))

    # Results
    for res in results_data:
        story.append(Paragraph(res['test_name'].upper(), styles["test"]))

        raw_val = str(res.get('result_value', 'N/A'))
        val = escape(raw_val)
        val_color = colors.black
        ref_range = res.get('reference_range') or ''

        m = re.match(r'\s*([\d.]+)\s*[-–]\s*([\d.]+)', str(ref_range))
        try:
            fval = float(raw_val)
            if m:
                lo, hi = float(m.group(1)), float(m.group(2))
                if fval < lo or fval > hi:
                    val_color = colors.red
        except (ValueError, TypeError):
            pass

        table_data = [
            ['TEST', 'RESULT', 'REFERENCE RANGE'],
            [res['test_name'],
             Paragraph(f"<font color='{val_color}'><b>{val}</b></font>", styles["normal"]),
             escape(str(res.get('reference_range') or 'N/A'))],
        ]
        t = Table(table_data, colWidths=[3*inch, 1.5*inch, 3.1*inch])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor("#64748B")),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 4),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('TOPPADDING', (0, 1), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 4),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ]))
        story.append(t)
        story.append(Spacer(1, 10))

        if res.get('interpretation'):
            story.append(Paragraph("<b>INTERPRETATION:</b>", styles["normal"]))
            story.append(Spacer(1, 2))
            story.append(Paragraph(escape(str(res['interpretation'])), styles["interp"]))
            story.append(Spacer(1, 15))

    # Doctor signature
    story.append(Spacer(1, 20))
    story.append(Paragraph(f"<i>{doctor_name}</i>", styles["normal"]))
    story.append(Paragraph(f"<i>{doctor_title}</i>", styles["normal"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph("Signature: ________________________", styles["normal"]))
    story.append(Spacer(1, 5))
    story.append(Paragraph(
        f"{lab_name.upper()} — FOR INQUIRIES CALL {phone.split('.')[-1].strip()}",
        styles["footer"],
    ))

    doc.build(story)
    return file_name


# ── RECEIPT (financial — for the patient) ─────────────────────────

def generate_receipt(patient, invoice, items_with_prices, cashier=None):
    """Financial receipt. No lab results. For the patient."""
    os.makedirs("reports", exist_ok=True)
    ts = _dt.datetime.now().strftime("%Y%m%d%H%M%S") + "_" + _uuid.uuid4().hex[:6]
    file_name = f"reports/receipt_{patient.lab_number}_{ts}.pdf"

    doc = SimpleDocTemplate(
        file_name, pagesize=A4,
        rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40,
    )

    styles = _styles()
    lab_name, phone, _, _ = _load_settings()
    story = []

    # Header
    _header(story, lab_name, phone, styles)
    story.append(Paragraph("<b>RECEIPT</b>",
                            ParagraphStyle('ReceiptTitle', fontSize=14, spaceAfter=10)))

    # Receipt meta
    date_str = invoice.created_at.strftime('%d %B %Y, %H:%M') if invoice.created_at else "N/A"
    receipt_no = getattr(invoice, 'invoice_number', None) or str(invoice.id)[:8].upper()

    meta_data = [
        [f"Receipt No: {receipt_no}", f"Date: {date_str}"],
        [f"Patient: {patient.name}", f"Lab No: {patient.lab_number}"],
    ]
    mt = Table(meta_data, colWidths=[3.5*inch, 3.5*inch])
    mt.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(mt)
    story.append(Spacer(1, 15))

    # Line items
    items_data = [['SERVICE', 'AMOUNT (KES)']]
    for item in items_with_prices:
        items_data.append([
            item['test_name'],
            f"{float(item['price']):,.2f}",
        ])
    items_data.append(['', ''])
    items_data.append(['TOTAL', f"{float(invoice.total_amount):,.2f}"])
    items_data.append(['PAID', f"{float(invoice.total_amount):,.2f}" if invoice.status == 'completed' else '0.00'])
    balance = 0.00 if invoice.status == 'completed' else float(invoice.total_amount)
    items_data.append(['BALANCE DUE', f"{balance:,.2f}"])

    it = Table(items_data, colWidths=[5*inch, 2*inch])
    it.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor("#64748B")),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('FONTNAME', (0, 1), (-1, -5), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('FONTNAME', (0, -3), (-1, -1), 'Helvetica-Bold'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('GRID', (0, 0), (-1, -4), 0.5, colors.HexColor("#E2E8F0")),
        ('LINEABOVE', (0, -3), (-1, -3), 1, colors.black),
    ]))
    story.append(it)
    story.append(Spacer(1, 20))

    # Payment method
    payment_line = f"Payment Method: {(invoice.payment_method or 'N/A').upper()}"
    story.append(Paragraph(payment_line, styles["normal"]))
    if cashier:
        story.append(Paragraph(f"Served by: {cashier}", styles["normal"]))
    story.append(Spacer(1, 20))

    # Footer
    story.append(Paragraph("Thank you. Karibu tena.", styles["normal"]))
    story.append(Spacer(1, 5))
    story.append(Paragraph(f"{lab_name.upper()} — {phone}", styles["footer"]))

    doc.build(story)
    return file_name
