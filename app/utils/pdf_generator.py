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

    lab_name = "ELVICARE DIAGNOSTIC LABORATORY"
    phone = "MAYFAIR CENTRE, GROUND FLOOR, RALPH BUNCHE ROAD"
    if os.path.exists("lab_settings.json"):
        with open("lab_settings.json", "r") as f:
            settings = json.load(f)
            lab_name = settings.get("lab_name", lab_name)
            phone = settings.get("phone", phone)

    # --- HEADER ---
    c.setFillColor(colors.HexColor("#0F172A"))
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, height - 50, lab_name.upper())
    
    c.setFont("Helvetica", 9)
    c.drawString(50, height - 65, phone)
    c.drawString(50, height - 78, "T +254 705 120 400 | lab@elvicare.com")

    # Line under header
    c.setLineWidth(1)
    c.setStrokeColor(colors.HexColor("#3B82F6"))
    c.line(50, height - 85, width - 50, height - 85)

    # --- PATIENT INFO ---
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 10)
    date_str = invoice.created_at.strftime('%d %B %Y') if invoice.created_at else "N/A"
    
    c.drawString(50, height - 105, f"Patient Name: {patient.name}")
    c.drawString(50, height - 120, f"Age: {patient.age or 'N/A'}  Gender: {patient.gender or 'N/A'}")
    c.drawString(50, height - 135, f"Patient ID: {patient.lab_number}")

    c.drawString(350, height - 105, f"Date: {date_str}")
    c.drawString(350, height - 120, f"Sample ID: {str(invoice.id)[:8].upper()}")
    c.drawString(350, height - 135, f"Referring Doctor: EXTERNAL REFERRAL")

    c.line(50, height - 145, width - 50, height - 145)

    # --- RESULTS TABLE ---
    y = height - 170
    for res in results_data:
        # Test Name Header
        c.setFont("Helvetica-Bold", 12)
        c.drawString(50, y, f"{res['test_name'].upper()}")
        y -= 20

        # Table Header
        c.setFillColor(colors.HexColor("#F1F5F9"))
        c.rect(50, y - 5, width - 100, 20, fill=1, stroke=0)
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(55, y, "TEST")
        c.drawString(200, y, "RESULT")
        c.drawString(350, y, "BIOLOGICAL REFERENCE RANGE")
        
        # Table Row
        c.setFont("Helvetica", 10)
        c.drawString(55, y - 20, res['test_name'])
        
        # Highlight abnormal results in red
        val = str(res.get('result_value', ''))
        try:
            if float(val) > 4.0: # Assuming PSA normal is < 4
                c.setFillColor(colors.red)
                c.setFont("Helvetica-Bold", 10)
        except ValueError:
            pass
            
        c.drawString(200, y - 20, f"{val} ng/ml")
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 8)
        
        # Reference range (can be multi-line)
        ref = str(res.get('reference_range') or "N/A")
        c.drawString(350, y - 20, ref)
        
        y -= 45

        # Interpretation
        if res.get('interpretation'):
            c.setFont("Helvetica-Bold", 10)
            c.drawString(50, y, "INTERPRETATION:")
            y -= 15
            c.setFont("Helvetica", 8)
            
            # Wrap text roughly
            text = res['interpretation']
            lines = [text[i:i+100] for i in range(0, len(text), 100)]
            for line in lines:
                c.drawString(50, y, line)
                y -= 12
        
        y -= 20

    # --- SIGNATURE & FOOTER ---
    c.setFont("Helvetica-Oblique", 10)
    c.drawString(50, 100, "Dr. Francis M. Ndiang'ui")
    c.drawString(50, 85, "Consultant Pathologist")
    
    # Footer Address
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawString(50, 50, "MAYFAIR CENTRE, GROUND FLOOR, RALPH BUNCHE ROAD, UPPER HILL")
    c.drawString(50, 40, "T +254 20 273 1650 +254 20 273 1651 | M +254 705 120 400")

    c.save()
    return file_name
