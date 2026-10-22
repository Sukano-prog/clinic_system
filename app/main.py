from fastapi import FastAPI, Depends, HTTPException, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import engine, Base, get_db
from app.models.patient import Patient
from app.models.test import Test
from app.models.invoice import Invoice, InvoiceItem
from app.models.result import Result
from app.utils.pdf_generator import generate_lab_report
from app.utils.auth import verify_password, get_password_hash, create_access_token, verify_token
from pydantic import BaseModel
from typing import List, Optional
import uuid
import datetime
import os
import json

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Elvicare Lab System", version="1.0.0")
security = HTTPBearer()

DEFAULT_EMAIL = "admin@elvicare.com"
DEFAULT_PASSWORD_HASH = get_password_hash("elvicare123")

# --- SCHEMAS ---
class LoginRequest(BaseModel):
    email: str
    password: str

class TestCreate(BaseModel):
    name: str
    price: float
    category: Optional[str] = None
    reference_range: Optional[str] = None
    interpretation: Optional[str] = None

class TestResponse(BaseModel):
    id: uuid.UUID
    name: str
    price: float
    category: Optional[str]
    reference_range: Optional[str]
    interpretation: Optional[str]
    class Config: from_attributes = True

class InvoiceCreate(BaseModel):
    patient_id: uuid.UUID
    test_ids: List[uuid.UUID]

class InvoiceResponse(BaseModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    total_amount: float
    status: str
    class Config: from_attributes = True

class PaymentCreate(BaseModel):
    amount: float
    method: str
    reference: Optional[str] = None

class ResultCreate(BaseModel):
    test_id: uuid.UUID
    result_value: str
    reference_range: Optional[str] = None

class SettingsModel(BaseModel):
    lab_name: str
    phone: str

class PatientCreate(BaseModel):
    name: str
    age: Optional[int] = None
    gender: Optional[str] = None
    phone: Optional[str] = None

class PatientResponse(BaseModel):
    id: uuid.UUID
    lab_number: str
    name: str
    age: Optional[int]
    gender: Optional[str]
    phone: Optional[str]
    created_at: datetime.datetime
    class Config: from_attributes = True

# --- AUTHENTICATION ---
@app.post("/api/v1/login")
def login(data: LoginRequest):
    if data.email != DEFAULT_EMAIL or not verify_password(data.password, DEFAULT_PASSWORD_HASH):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token(data={"sub": data.email})
    return {"access_token": token, "token_type": "bearer"}

def get_current_user(credentials: HTTPAuthorizationCredentials = Security(security)):
    if verify_token(credentials.credentials) is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    return True

# --- PATIENTS ---
@app.post("/api/v1/patients", response_model=PatientResponse)
def register_patient(patient: PatientCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    today = datetime.datetime.now()
    prefix = f"LAB-{today.year}-"
    count_today = db.query(Patient).filter(Patient.lab_number.like(f"{prefix}%")).count()
    lab_number = f"{prefix}{count_today + 1:04d}"
    new_patient = Patient(lab_number=lab_number, name=patient.name, age=patient.age, gender=patient.gender, phone=patient.phone)
    db.add(new_patient)
    db.commit()
    db.refresh(new_patient)
    return new_patient

@app.get("/api/v1/patients", response_model=List[PatientResponse])
def get_patients(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    return db.query(Patient).order_by(Patient.created_at.desc()).all()

# --- TESTS ---
@app.post("/api/v1/tests", response_model=TestResponse)
def create_test(test: TestCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    new_test = Test(
        name=test.name, price=test.price, category=test.category, 
        reference_range=test.reference_range, interpretation=test.interpretation
    )
    db.add(new_test)
    db.commit()
    db.refresh(new_test)
    return new_test

@app.get("/api/v1/tests", response_model=List[TestResponse])
def get_tests(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    return db.query(Test).all()

# --- INVOICES & PAYMENTS ---
@app.post("/api/v1/invoices", response_model=InvoiceResponse)
def create_invoice(invoice_data: InvoiceCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    patient = db.query(Patient).filter(Patient.id == invoice_data.patient_id).first()
    if not patient: raise HTTPException(404, "Patient not found")
    
    total = 0.0
    tests = []
    for t_id in invoice_data.test_ids:
        test = db.query(Test).filter(Test.id == t_id).first()
        if not test: raise HTTPException(404, f"Test {t_id} not found")
        total += float(test.price)
        tests.append(test)
        
    new_invoice = Invoice(patient_id=patient.id, total_amount=total, status="pending")
    db.add(new_invoice)
    db.commit()
    db.refresh(new_invoice)
    
    for test in tests:
        db.add(InvoiceItem(invoice_id=new_invoice.id, test_id=test.id, price=test.price))
    db.commit()
    return new_invoice

@app.get("/api/v1/invoices")
def get_all_invoices(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    invoices = db.query(Invoice).order_by(Invoice.created_at.desc()).all()
    result = []
    for inv in invoices:
        patient = db.query(Patient).filter(Patient.id == inv.patient_id).first()
        result.append({
            "id": inv.id, "patient_name": patient.name if patient else "Unknown",
            "total_amount": float(inv.total_amount), "status": inv.status, "created_at": inv.created_at
        })
    return result

@app.post("/api/v1/invoices/{invoice_id}/pay")
def record_payment(invoice_id: uuid.UUID, payment: PaymentCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice: raise HTTPException(404, "Invoice not found")
    invoice.status = "paid"
    db.commit()
    return {"message": "Payment recorded"}

@app.post("/api/v1/invoices/{invoice_id}/results")
def record_results(invoice_id: uuid.UUID, results: List[ResultCreate], db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice: raise HTTPException(404, "Invoice not found")
    for res in results:
        test = db.query(Test).filter(Test.id == res.test_id).first()
        ref_range = res.reference_range or (test.reference_range if test else None)
        db.add(Result(
            invoice_id=invoice.id, test_id=res.test_id, 
            result_value=res.result_value, reference_range=ref_range
        ))
    db.commit()
    return {"message": "Results saved"}

# --- SETTINGS ---
@app.get("/api/v1/settings")
def get_settings(user: dict = Depends(get_current_user)):
    if os.path.exists("lab_settings.json"):
        with open("lab_settings.json", "r") as f: return json.load(f)
    return {"lab_name": "ELVICARE DIAGNOSTIC LABORATORY", "phone": "Fortis Suites, Upper Hill"}

@app.post("/api/v1/settings")
def save_settings(settings: SettingsModel, user: dict = Depends(get_current_user)):
    with open("lab_settings.json", "w") as f: json.dump(settings.dict(), f)
    return {"message": "Settings updated"}

# --- DASHBOARD STATS ---
@app.get("/api/v1/dashboard/stats")
def get_dashboard_stats(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    today = datetime.datetime.now().date()
    
    # Using SQLAlchemy func to cast the datetime to date
    patients_today = db.query(Patient).filter(func.date(Patient.created_at) == today).count()
    
    revenue_query = db.query(Invoice).filter(
        func.date(Invoice.created_at) == today,
        Invoice.status == "paid"
    ).all()
    revenue_today = sum([float(inv.total_amount) for inv in revenue_query])
    
    pending_invoices = db.query(Invoice).filter(Invoice.status == "pending").count()
    
    return {
        "patients_today": patients_today,
        "revenue_today": revenue_today,
        "pending_invoices": pending_invoices
    }

# --- PRINT PDF ---
@app.get("/api/v1/invoices/{invoice_id}/print")
def print_report(invoice_id: uuid.UUID, db: Session = Depends(get_db)):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice: raise HTTPException(404, "Invoice not found")
    patient = db.query(Patient).filter(Patient.id == invoice.patient_id).first()
    
    results_records = db.query(Result).filter(Result.invoice_id == invoice_id).all()
    results_data = []
    for res in results_records:
        test = db.query(Test).filter(Test.id == res.test_id).first()
        results_data.append({
            "test_name": test.name if test else "Unknown", 
            "result_value": res.result_value, 
            "reference_range": res.reference_range,
            "interpretation": test.interpretation if test else None
        })
        
    file_path = generate_lab_report(invoice.id, patient, invoice, results_data)
    return FileResponse(path=file_path, filename=f"{patient.lab_number}_report.pdf", media_type="application/pdf")

# --- SERVE FRONTEND ---
frontend_path = "app/frontend"
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
