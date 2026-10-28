from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
import os
import json
from app.database import SessionLocal
import re
from xml.sax.saxutils import escape

def generate_lab_report(invoice_id, patient, invoice, results_data, payment_method=None):
    os.makedirs("reports", exist_ok=True)
    import datetime as _dt, uuid as _uuid
    version_tag = _dt.datetime.now().strftime("%Y%m%d%H%M%S") + "_" + _uuid.uuid4().hex[:6]
    file_name = f"reports/report_{patient.lab_number}_{version_tag}.pdf"
    
    # REDUCED MARGINS
    doc = SimpleDocTemplate(
        file_name, pagesize=A4,
        rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30
    )
    
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('TitleStyle', parent=styles['Heading1'], fontSize=14, alignment=0, spaceAfter=2)
    normal_style = ParagraphStyle('NormalStyle', parent=styles['Normal'], fontSize=9, leading=12)
    interp_style = ParagraphStyle('InterpStyle', parent=styles['Normal'], fontSize=8, leading=10, textColor=colors.HexColor("#333333"), spaceAfter=10)
    
    # Load settings from DB (falls back to file then hardcoded)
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
    # env overrides (Render)
    lab_name = os.getenv("LAB_NAME") or lab_name
    phone = os.getenv("LAB_PHONE") or phone
    doctor_name = os.getenv("DOCTOR_NAME") or doctor_name
    doctor_title = os.getenv("DOCTOR_TITLE") or doctor_title

    story = []

    # --- HEADER WITH LOGO ---
    logo_path = "app/frontend/logo.png"
    if os.path.exists(logo_path):
        img = Image(logo_path, width=0.8*inch, height=0.8*inch)
        img.hAlign = 'LEFT'
        story.append(img)
    
    story.append(Spacer(1, 5))
    story.append(Paragraph(lab_name.upper(), title_style))
    story.append(Paragraph(phone, normal_style))
    story.append(Spacer(1, 10))

    # --- PATIENT INFO TABLE ---
    date_str = invoice.created_at.strftime('%d %B %Y') if invoice.created_at else "N/A"
    
    # Safely get ID Number and Age
    id_num = getattr(patient, 'id_number', None) or "N/A"
    age_val = getattr(patient, "age", None) or "N/A"
    gender_val = patient.gender if patient.gender else "N/A"
    
    patient_data = [
        [f"Patient Name: {patient.name}", f"Date: {date_str}"],
        [f"Age: {age_val}  |  Gender: {gender_val}", f"Invoice #: {getattr(invoice, 'invoice_number', None) or str(invoice.id)[:8].upper()}"],
        [f"Lab No: {patient.lab_number}  |  ID No: {id_num}", ""]
    ]
    
    patient_table = Table(patient_data, colWidths=[3.8*inch, 3.8*inch])
    patient_table.setStyle(TableStyle([
        ('FONTNAME', (0,0), (-1,-1), 'Helvetica'),
        ('FONTSIZE', (0,0), (-1,-1), 9),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(patient_table)
    story.append(Spacer(1, 15))

    # --- RESULTS ---
    for res in results_data:
        story.append(Paragraph(f"{res['test_name'].upper()}", ParagraphStyle('TestName', parent=styles['Heading2'], fontSize=11, spaceAfter=4)))
        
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
            [res['test_name'], Paragraph(f"<font color='{val_color}'><b>{val}</b></font>", normal_style), escape(str(res.get('reference_range') or 'N/A'))]
        ]
        
        t = Table(table_data, colWidths=[3*inch, 1.5*inch, 3.1*inch])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#F1F5F9")),
            ('TEXTCOLOR', (0,0), (-1,0), colors.HexColor("#64748B")),
            ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
            ('FONTSIZE', (0,0), (-1,0), 8),
            ('BOTTOMPADDING', (0,0), (-1,0), 4),
            ('ALIGN', (0,0), (-1,-1), 'LEFT'),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('FONTNAME', (0,1), (-1,-1), 'Helvetica'),
            ('FONTSIZE', (0,1), (-1,-1), 9),
            ('TOPPADDING', (0,1), (-1,-1), 4),
            ('BOTTOMPADDING', (0,1), (-1,-1), 4),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#E2E8F0")),
        ]))
        story.append(t)
        story.append(Spacer(1, 10))

        if res.get('interpretation'):
            story.append(Paragraph("<b>INTERPRETATION:</b>", normal_style))
            story.append(Spacer(1, 2))
            story.append(Paragraph(escape(str(res['interpretation'])), interp_style))
            story.append(Spacer(1, 15))

    # --- BILLING SUMMARY ---
    billing_data = [
        ["BILLING SUMMARY", ""],
        ["Total Amount:", f"KES {float(invoice.total_amount):,.2f}"],
        ["Payment Method:", (payment_method or "N/A").upper()],
        ["Payment Status:", invoice.status.upper()],
        ["Balance Due:", "KES 0.00" if invoice.status == "completed" else f"KES {float(invoice.total_amount):,.2f}"]
    ]
    
    billing_table = Table(billing_data, colWidths=[4*inch, 3.6*inch])
    billing_table.setStyle(TableStyle([
        ('SPAN', (0,0), (1,0)),
        ('BACKGROUND', (0,0), (1,0), colors.HexColor("#F1F5F9")),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTNAME', (0,1), (0,-1), 'Helvetica-Bold'),
        ('FONTNAME', (1,1), (1,-1), 'Helvetica'),
        ('ALIGN', (1,0), (1,-1), 'RIGHT'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#E2E8F0")),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('FONTSIZE', (0,0), (-1,-1), 9),
    ]))
    story.append(billing_table)

    # --- FOOTER ---
    story.append(Spacer(1, 20))
    story.append(Paragraph(f"<i>{doctor_name}</i>", normal_style))
    story.append(Paragraph(f"<i>{doctor_title}</i>", normal_style))
    story.append(Spacer(1, 5))
    story.append(Paragraph("ELVICARE DIAGNOSTIC LABORATORY - FOR ANY INQUIRIES CALL 0714442952", ParagraphStyle('Footer', parent=styles['Normal'], fontSize=7, textColor=colors.gray)))

    doc.build(story)
    return file_name
