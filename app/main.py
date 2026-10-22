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
import uuid, datetime, os, json

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Elvicare Lab System", version="1.0.0")
security = HTTPBearer()

DEFAULT_EMAIL = "admin@elvicare.com"
DEFAULT_PASSWORD_HASH = get_password_hash("elvicare123")

class LoginRequest(BaseModel):
    email: str
    password: str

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

class OrderCreate(BaseModel):
    patient_id: uuid.UUID
    test_ids: List[uuid.UUID]

class ResultCreate(BaseModel):
    test_id: uuid.UUID
    result_value: str

class SettingsModel(BaseModel):
    lab_name: str
    phone: str
    doctor_name: Optional[str] = None
    doctor_title: Optional[str] = None

# ENDPOINTS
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

@app.post("/api/v1/tests", response_model=TestResponse)
def create_test(test: TestCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    new_test = Test(name=test.name, price=test.price, category=test.category, reference_range=test.reference_range, interpretation=test.interpretation)
    db.add(new_test)
    db.commit()
    db.refresh(new_test)
    return new_test


# --- UPDATE EXISTING TEST ---
@app.put("/api/v1/tests/{test_id}", response_model=TestResponse)
def update_test(test_id: uuid.UUID, test: TestCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    db_test = db.query(Test).filter(Test.id == test_id).first()
    if not db_test:
        raise HTTPException(status_code=404, detail="Test not found")
    
    db_test.name = test.name
    db_test.price = test.price
    db_test.category = test.category
    db_test.reference_range = test.reference_range
    db_test.interpretation = test.interpretation
    
    db.commit()
    db.refresh(db_test)
    return db_test

@app.get("/api/v1/tests", response_model=List[TestResponse])
def get_tests(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    return db.query(Test).all()

# 1. RECEPTION: SAVE ORDER AND QUEUE
@app.post("/api/v1/orders")
def create_order(invoice_data: OrderCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    patient = db.query(Patient).filter(Patient.id == invoice_data.patient_id).first()
    if not patient: raise HTTPException(404, "Patient not found")
    
    total = 0.0
    tests = []
    for t_id in invoice_data.test_ids:
        test = db.query(Test).filter(Test.id == t_id).first()
        if not test: raise HTTPException(404, f"Test {t_id} not found")
        total += float(test.price)
        tests.append(test)
        
    new_invoice = Invoice(patient_id=patient.id, total_amount=total, status="pending_results")
    db.add(new_invoice)
    db.commit()
    db.refresh(new_invoice)
    
    for test in tests:
        db.add(InvoiceItem(invoice_id=new_invoice.id, test_id=test.id, price=test.price))
    db.commit()
    return {"message": "Order queued successfully", "invoice_id": new_invoice.id}

# 2. LAB WORK: GET PENDING ORDERS
@app.get("/api/v1/lab/pending")
def get_pending_orders(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    orders = db.query(Invoice).filter(Invoice.status == "pending_results").all()
    result = []
    for order in orders:
        patient = db.query(Patient).filter(Patient.id == order.patient_id).first()
        items = db.query(InvoiceItem).filter(InvoiceItem.invoice_id == order.id).all()
        test_names = []
        for item in items:
            test = db.query(Test).filter(Test.id == item.test_id).first()
            if test: test_names.append(test.name)
            
        result.append({
            "invoice_id": order.id,
            "patient_name": patient.name,
            "lab_number": patient.lab_number,
            "tests": test_names,
            "created_at": order.created_at
        })
    return result

# 3. LAB WORK: SUBMIT RESULTS
@app.post("/api/v1/lab/{invoice_id}/results")
def record_results(invoice_id: uuid.UUID, results: List[ResultCreate], db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice: raise HTTPException(404, "Invoice not found")
    
    for res in results:
        db.add(Result(invoice_id=invoice.id, test_id=res.test_id, result_value=res.result_value))
    
    invoice.status = "completed" # Ready for billing/print
    db.commit()
    return {"message": "Results saved successfully"}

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

@app.get("/api/v1/invoices/{invoice_id}/print")
def print_report(invoice_id: uuid.UUID, db: Session = Depends(get_db)):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice: raise HTTPException(404, "Invoice not found")
    patient = db.query(Patient).filter(Patient.id == invoice.patient_id).first()
    
    items = db.query(InvoiceItem).filter(InvoiceItem.invoice_id == invoice_id).all()
    results_data = []
    
    for item in items:
        test = db.query(Test).filter(Test.id == item.test_id).first()
        result = db.query(Result).filter(Result.invoice_id == invoice_id, Result.test_id == item.test_id).first()
        
        results_data.append({
            "test_name": test.name if test else "Unknown",
            "result_value": result.result_value if result else "PENDING",
            "reference_range": test.reference_range if test else "",
            "interpretation": test.interpretation if test else ""
        })
        
    file_path = generate_lab_report(invoice.id, patient, invoice, results_data)
    return FileResponse(path=file_path, filename=f"{patient.lab_number}_report.pdf", media_type="application/pdf")

@app.get("/api/v1/dashboard/stats")
def get_dashboard_stats(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    today = datetime.datetime.now().date()
    patients_today = db.query(Patient).filter(func.date(Patient.created_at) == today).count()
    revenue_query = db.query(Invoice).filter(func.date(Invoice.created_at) == today, Invoice.status == "completed").all()
    revenue_today = sum([float(inv.total_amount) for inv in revenue_query])
    pending_orders = db.query(Invoice).filter(Invoice.status == "pending_results").count()
    return {"patients_today": patients_today, "revenue_today": revenue_today, "pending_invoices": pending_orders}

@app.get("/api/v1/settings")
def get_settings(user: dict = Depends(get_current_user)):
    if os.path.exists("lab_settings.json"):
        with open("lab_settings.json", "r") as f: return json.load(f)
    return {"lab_name": "ELVICARE DIAGNOSTIC LABORATORY", "phone": "Fortis Suites, Upper Hill", "doctor_name": "[DOCTOR NAME]", "doctor_title": "[CONSULTANT TITLE]"}

@app.post("/api/v1/settings")
def save_settings(settings: SettingsModel, user: dict = Depends(get_current_user)):
    with open("lab_settings.json", "w") as f: json.dump(settings.dict(), f)
    return {"message": "Settings updated"}

frontend_path = "app/frontend"
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
