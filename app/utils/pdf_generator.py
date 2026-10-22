from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
import os
import json

def generate_lab_report(invoice_id, patient, invoice, results_data):
    os.makedirs("reports", exist_ok=True)
    file_name = f"reports/report_{patient.lab_number}.pdf"
    c = canvas.Canvas(file_name, pagesize=A4)
    width, height = A4

    # Load settings
    lab_name = "ELVICARE DIAGNOSTIC LABORATORY"
    phone = "[PHYSICAL ADDRESS PLACEHOLDER]"
    doctor_name = "[DOCTOR NAME PLACEHOLDER]"
    doctor_title = "[CONSULTANT TITLE PLACEHOLDER]"
    
    if os.path.exists("lab_settings.json"):
        with open("lab_settings.json", "r") as f:
            settings = json.load(f)
            lab_name = settings.get("lab_name", lab_name)
            phone = settings.get("phone", phone)
            doctor_name = settings.get("doctor_name", doctor_name)
            doctor_title = settings.get("doctor_title", doctor_title)

    # --- HEADER WITH LOGO ---
    logo_path = "app/frontend/logo.png"
    if os.path.exists(logo_path):
        try:
            logo = ImageReader(logo_path)
            c.drawImage(logo, 50, height - 130, width=110, height=110, preserveAspectRatio=True, mask='auto')
        except Exception:
            pass

    # Lab Details
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(180, height - 60, lab_name.upper())
    
    c.setFont("Helvetica", 10)
    c.drawString(180, height - 80, phone)
    c.drawString(180, height - 95, "[PHONE NUMBER 1 PLACEHOLDER] | [PHONE NUMBER 2 PLACEHOLDER]")
    c.drawString(180, height - 110, "[EMAIL ADDRESS PLACEHOLDER]")

    c.setLineWidth(1)
    c.setStrokeColor(colors.HexColor("#3B82F6"))
    c.line(50, height - 140, width - 50, height - 140)

    # --- PATIENT DETAILS ---
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 10)
    date_str = invoice.created_at.strftime('%d %B %Y') if invoice.created_at else "N/A"
    
    c.drawString(50, height - 170, f"Patient Name: {patient.name}")
    c.drawString(50, height - 185, f"Age: {patient.age or 'N/A'}  Gender: {patient.gender or 'N/A'}")
    c.drawString(50, height - 200, f"Patient ID: {patient.lab_number}")

    c.drawString(350, height - 170, f"Date: {date_str}")
    c.drawString(350, height - 185, f"Invoice ID: {str(invoice.id)[:8].upper()}")

    c.line(50, height - 215, width - 50, height - 215)

    # --- RESULTS TABLE ---
    y = height - 245
    for res in results_data:
        c.setFont("Helvetica-Bold", 12)
        c.drawString(50, y, f"{res['test_name'].upper()}")
        y -= 20

        c.setFillColor(colors.HexColor("#F1F5F9"))
        c.rect(50, y - 5, width - 100, 20, fill=1, stroke=0)
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(55, y, "TEST")
        c.drawString(250, y, "RESULT")
        c.drawString(400, y, "REFERENCE RANGE")
        
        c.setFont("Helvetica", 10)
        c.drawString(55, y - 20, res['test_name'])
        
        val = str(res.get('result_value', ''))
        try:
            if float(val) > 4.0:
                c.setFillColor(colors.red)
                c.setFont("Helvetica-Bold", 10)
        except ValueError:
            pass
            
        c.drawString(250, y - 20, val)
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 8)
        
        ref = str(res.get('reference_range') or "N/A")
        c.drawString(400, y - 20, ref)
        
        y -= 45

        if res.get('interpretation'):
            c.setFont("Helvetica-Bold", 10)
            c.drawString(50, y, "INTERPRETATION:")
            y -= 15
            c.setFont("Helvetica", 8)
            
            text = res['interpretation']
            lines = [text[i:i+110] for i in range(0, len(text), 110)]
            for line in lines:
                c.drawString(50, y, line)
                y -= 12
        
        y -= 20

    # --- FOOTER (PLACEHOLDERS) ---
    c.setFont("Helvetica-Oblique", 10)
    c.drawString(50, 80, doctor_name)
    c.drawString(50, 65, doctor_title)
    
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawString(50, 40, "[FULL PHYSICAL ADDRESS PLACEHOLDER] | T [PHONE] | M [MOBILE]")

    c.save()
    return file_name
