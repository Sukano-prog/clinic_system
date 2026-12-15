from sqlalchemy import Column, String, func, DateTime, Integer, Numeric, ForeignKey
try:
    from sqlalchemy.dialects.postgresql import UUID
except:
    UUID = None
from app.database import Base
from fastapi import FastAPI, Depends, HTTPException, Security, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from app.database import engine, Base, get_db, SessionLocal
from app.models.patient import Patient
from app.models.settings import LabSettings
from app.models.test import Test
from app.models.invoice import Invoice, InvoiceItem
from app.models.result import Result
from app.utils.pdf_generator import generate_lab_report, generate_receipt
from app.utils.auth import verify_password, get_password_hash, create_access_token, verify_token
from pydantic import BaseModel
from typing import List, Optional
import uuid, datetime, os, json, subprocess, shutil
from datetime import datetime, timezone, time, timedelta


class Appointment(Base):
    __tablename__ = "appointments"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    patient_name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    date = Column(String, nullable=False) # e.g. '2026-10-25'
    time = Column(String, nullable=False) # e.g. '10:30'
    notes = Column(String, nullable=True)
    status = Column(String, default="Scheduled")



class User(Base):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default="admin")
    is_active = Column(String(10), default="true")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Elvicare Lab System", version="1.0.0")

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    # Log the error to the terminal for the developer
    print(f"🚨 SERVER ERROR on {request.url.path}: {str(exc)}")
    
    # Return a clean message to the frontend
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please try again or contact support."}
    )


security = HTTPBearer()

class LoginRequest(BaseModel):
    email: str
    password: str

@app.on_event("startup")
def seed_admin_user():
    """Create the default admin on first boot only."""
    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            admin_email = os.environ.get("ADMIN_EMAIL", "admin@elvicare.com")
            admin_hash = os.environ.get("ADMIN_PASSWORD_HASH")
            if admin_hash:
                db.add(User(
                    email=admin_email,
                    password_hash=admin_hash,
                    role="admin",
                    is_active="true"
                ))
                db.commit()
                print(f"✅ Seeded admin user: {admin_email}")
            else:
                print("⚠️ ADMIN_PASSWORD_HASH missing — skipping seed.")
        else:
            print("ℹ️ Users table already populated — skipping seed.")
    finally:
        db.close()

@app.post("/api/v1/login")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email, User.is_active == "true").first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token(data={"sub": user.email, "role": user.role})
    return {"access_token": token, "token_type": "bearer"}

class PasswordResetRequest(BaseModel):
    email: str
    reset_code: str
    new_password: str

@app.post("/api/v1/reset-password")
def reset_password(data: PasswordResetRequest, db: Session = Depends(get_db)):
    master = os.environ.get("MASTER_RESET_CODE", "ELVICARE-RESET-2026")
    if data.reset_code != master:
        raise HTTPException(status_code=401, detail="Invalid reset code")
    user = db.query(User).filter(User.email == data.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.password_hash = get_password_hash(data.new_password)
    db.commit()
    return {"message": "Password reset successfully"}

def get_current_user(credentials: HTTPAuthorizationCredentials = Security(security)):
    payload = verify_token(credentials.credentials)
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    return payload

def require_role(*allowed_roles: str):
    def role_checker(user: dict = Depends(get_current_user)):
        if user.get("role") not in allowed_roles:
            raise HTTPException(status_code=403, detail="Not authorized for this action")
        return user
    return role_checker

class UserCreate(BaseModel):
    email: str
    password: str
    role: str = "receptionist"

class UserUpdate(BaseModel):
    email: Optional[str] = None
    password: Optional[str] = None
    role: Optional[str] = None
    is_active: Optional[str] = None

class UserResponse(BaseModel):
    id: str
    email: str
    role: str
    is_active: str
    created_at: Optional[datetime] = None

VALID_ROLES = {"admin", "lab_technician", "receptionist"}


# ============ USER MANAGEMENT (admin only) ============

@app.get("/api/v1/users")
def list_users(db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [{
        "id": u.id, "email": u.email, "role": u.role,
        "is_active": u.is_active,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    } for u in users]

@app.post("/api/v1/users")
def create_user(payload: UserCreate, db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    if payload.role not in VALID_ROLES:
        raise HTTPException(400, f"Invalid role. Must be one of: {', '.join(sorted(VALID_ROLES))}")
    if len(payload.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(400, "Email already registered")
    new_user = User(
        email=payload.email,
        password_hash=get_password_hash(payload.password),
        role=payload.role,
        is_active="true",
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return {"id": new_user.id, "email": new_user.email, "role": new_user.role, "is_active": new_user.is_active}

@app.put("/api/v1/users/{user_id}")
def update_user(user_id: str, payload: UserUpdate, db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(404, "User not found")
    if payload.email: u.email = payload.email
    if payload.password:
        if len(payload.password) < 8:
            raise HTTPException(400, "Password must be at least 8 characters")
        u.password_hash = get_password_hash(payload.password)
    if payload.role:
        if payload.role not in VALID_ROLES:
            raise HTTPException(400, f"Invalid role. Must be one of: {', '.join(sorted(VALID_ROLES))}")
        u.role = payload.role
    if payload.is_active is not None:
        u.is_active = payload.is_active
    db.commit()
    db.refresh(u)
    return {"id": u.id, "email": u.email, "role": u.role, "is_active": u.is_active}

@app.delete("/api/v1/users/{user_id}")
def delete_user(user_id: str, db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(404, "User not found")
    if u.email == user.get("sub"):
        raise HTTPException(400, "Cannot delete your own account")
    if u.role == "admin":
        admin_count = db.query(User).filter(User.role == "admin", User.is_active == "true").count()
        if admin_count <= 1:
            raise HTTPException(400, "Cannot delete the last admin account")
    db.delete(u)
    db.commit()
    return {"ok": True, "deleted": user_id}

class TestCreate(BaseModel):
    name: str
    price: float
    category: Optional[str] = None
    reference_range: Optional[str] = None
    interpretation: Optional[str] = None

class TestResponse(BaseModel):
    id: str
    name: str
    price: float
    category: Optional[str]
    reference_range: Optional[str]
    interpretation: Optional[str]
    class Config: from_attributes = True

class PatientCreate(BaseModel):
    name: str
    id_number: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    phone: Optional[str] = None

class PatientResponse(BaseModel):
    id: str
    lab_number: str
    id_number: Optional[str] = None
    name: str
    age: Optional[int]
    gender: Optional[str]
    phone: Optional[str]
    created_at: datetime
    class Config: from_attributes = True

class OrderCreate(BaseModel):
    patient_id: str
    test_ids: List[str]

class ResultCreate(BaseModel):
    test_id: str
    result_value: str

class ResultSubmit(BaseModel):
    results: List[ResultCreate]
    payment_method: Optional[str] = None

class SettingsModel(BaseModel):
    lab_name: str
    phone: str
    doctor_name: Optional[str] = None
    doctor_title: Optional[str] = None

# ENDPOINTS
@app.get("/api/v1/printer/status")
def printer_status(user: dict = Depends(get_current_user)):
    """Returns whether a printer is available on this machine."""
    if shutil.which("lpstat") is None:
        return {"available": False, "reason": "CUPS not installed", "printers": [], "default": None}
    try:
        default = subprocess.run(["lpstat", "-d"], capture_output=True, text=True, timeout=5)
        printers = subprocess.run(["lpstat", "-p"], capture_output=True, text=True, timeout=5)
        has_default = default.returncode == 0 and "system default destination:" in default.stdout
        has_any = printers.returncode == 0 and printers.stdout.strip() != ""
        name = None
        if has_default:
            name = default.stdout.split("system default destination:")[-1].strip()
        return {
            "available": has_default or has_any,
            "default": name,
            "printers": [l.split()[1] for l in printers.stdout.splitlines() if l.startswith("printer")] if has_any else []
        }
    except Exception as e:
        return {"available": False, "reason": str(e), "printers": [], "default": None}


@app.post("/api/v1/patients", response_model=PatientResponse)
def register_patient(patient: PatientCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    today = datetime.now(timezone.utc)
    prefix = f"LAB-{today.year}-"
    last = db.query(func.max(Patient.lab_number)).filter(Patient.lab_number.like(f"{prefix}%")).scalar()
    next_num = 1
    if last:
        try:
            next_num = int(last.rsplit("-", 1)[1]) + 1
        except (ValueError, IndexError):
            pass
    lab_number = f"{prefix}{next_num:04d}"
    new_patient = Patient(
        lab_number=lab_number, 
        id_number=patient.id_number,
        name=patient.name, 
        age=patient.age, 
        gender=patient.gender, 
        phone=patient.phone
    )
    db.add(new_patient)
    db.commit()
    db.refresh(new_patient)
    return new_patient


@app.get("/api/v1/patients", response_model=List[PatientResponse])
def get_patients(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    return db.query(Patient).order_by(Patient.created_at.desc()).all()

@app.post("/api/v1/tests", response_model=TestResponse)
def create_test(test: TestCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    new_test = Test(name=test.name, price=test.price, category=test.category, reference_range=test.reference_range, interpretation=test.interpretation)
    db.add(new_test)
    db.commit()
    db.refresh(new_test)
    return new_test


# --- UPDATE EXISTING TEST ---
@app.put("/api/v1/tests/{test_id}", response_model=TestResponse)
def update_test(test_id: str, test: TestCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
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

@app.delete("/api/v1/tests/{test_id}")
def delete_test(test_id: str, db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    test = db.query(Test).filter(Test.id == test_id).first()
    if not test:
        raise HTTPException(404, "Test not found")
    used = db.query(InvoiceItem).filter(InvoiceItem.test_id == test_id).count()
    if used > 0:
        raise HTTPException(400, f"Cannot delete: test is used in {used} invoice(s). Remove from invoices first.")
    db.delete(test)
    db.commit()
    return {"message": "Test deleted"}


@app.get("/api/v1/tests", response_model=List[TestResponse])
def get_tests(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    return db.query(Test).all()

@app.get("/api/v1/public/tests")
def get_public_tests(db: Session = Depends(get_db)):
    """Public read-only test catalogue for the marketing site (no auth)."""
    tests = db.query(Test).order_by(Test.name).all()
    return [
        {
            "name": t.name,
            "price": float(t.price) if t.price is not None else 0,
            "category": t.category or "",
        }
        for t in tests
    ]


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
        
    year = datetime.now(timezone.utc).year
    last = db.query(func.max(Invoice.invoice_number)).filter(Invoice.invoice_number.like(f"INV-{year}-%")).scalar()
    next_num = 1
    if last:
        try: next_num = int(last.rsplit("-", 1)[1]) + 1
        except (ValueError, IndexError): pass
    new_invoice = Invoice(patient_id=patient.id, invoice_number=f"INV-{year}-{next_num:04d}", total_amount=total, status="pending_results")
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
    if not orders:
        return []
    order_ids = [o.id for o in orders]
    patient_ids = list({o.patient_id for o in orders})
    patients = {p.id: p for p in db.query(Patient).filter(Patient.id.in_(patient_ids)).all()}
    items = db.query(InvoiceItem).filter(InvoiceItem.invoice_id.in_(order_ids)).all()
    test_ids = list({i.test_id for i in items})
    tests = {t.id: t for t in db.query(Test).filter(Test.id.in_(test_ids)).all()}
    items_by_invoice = {}
    for it in items:
        items_by_invoice.setdefault(it.invoice_id, []).append(it)
    result = []
    for order in orders:
        patient = patients.get(order.patient_id)
        if not patient: continue
        test_names = [tests[it.test_id].name for it in items_by_invoice.get(order.id, []) if it.test_id in tests]
        result.append({
            "invoice_id": order.id,
            "patient_name": patient.name,
            "lab_number": patient.lab_number,
            "tests": test_names,
            "created_at": order.created_at.strftime("%Y-%m-%d %H:%M") if order.created_at else ""
        })
    return result

# 3. LAB WORK: SUBMIT RESULTS
@app.post("/api/v1/invoices/{invoice_id}/pay")
def pay_invoice(invoice_id: str, payload: dict, db: Session = Depends(get_db), user: dict = Depends(require_role("admin", "receptionist"))):
    """Mark an invoice as paid without requiring lab results yet.
    Used when the patient pays at the front desk and leaves."""
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice: raise HTTPException(404, "Invoice not found")
    if invoice.status == "completed":
        raise HTTPException(400, "Invoice is already paid")
    if invoice.status == "cancelled":
        raise HTTPException(400, "Cannot pay a cancelled invoice")
    method = payload.get("payment_method")
    VALID_METHODS = {"Cash", "M-Pesa", "Card", "Insurance"}
    if method not in VALID_METHODS:
        raise HTTPException(400, f"Invalid payment method. Must be one of: {', '.join(sorted(VALID_METHODS))}")
    invoice.payment_method = method
    invoice.status = "completed"
    invoice.paid_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(invoice)
    return {"id": invoice.id, "status": invoice.status, "payment_method": invoice.payment_method, "paid_at": invoice.paid_at.isoformat() if invoice.paid_at else None}

@app.post("/api/v1/lab/{invoice_id}/results")
def record_results(invoice_id: str, payload: ResultSubmit, db: Session = Depends(get_db), user: dict = Depends(require_role("admin", "lab_technician"))):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice: raise HTTPException(404, "Invoice not found")
    
    for res in payload.results:
        test = db.query(Test).filter(Test.id == res.test_id).first()
        existing = db.query(Result).filter(Result.invoice_id == invoice.id, Result.test_id == res.test_id).first()
        snapshot = test.reference_range if test else None
        if existing:
            existing.result_value = res.result_value
            existing.reference_range = snapshot
        else:
            db.add(Result(invoice_id=invoice.id, test_id=res.test_id, result_value=res.result_value, reference_range=snapshot))
    
    VALID_METHODS = {"Cash", "M-Pesa", "Card", "Insurance"}
    # If invoice is already paid (e.g. via /pay endpoint), don't require payment_method here.
    # Otherwise, accept a method from the payload — backward compatible with the old flow.
    if invoice.status != "completed":
        if payload.payment_method not in VALID_METHODS:
            raise HTTPException(400, f"Invalid payment method. Must be one of: {', '.join(sorted(VALID_METHODS))}")
        invoice.payment_method = payload.payment_method
        invoice.status = "completed"
        invoice.paid_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Results saved successfully", "status": invoice.status, "payment_method": invoice.payment_method}

@app.get("/api/v1/invoices")
def get_all_invoices(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    invoices = db.query(Invoice).order_by(Invoice.created_at.desc()).all()
    result = []
    for inv in invoices:
        patient = db.query(Patient).filter(Patient.id == inv.patient_id).first()
        
        # Calculate total accurately from items if the invoice total is 0 or missing
        total = float(inv.total_amount or 0)
        if total == 0:
            items = db.query(InvoiceItem).filter(InvoiceItem.invoice_id == inv.id).all()
            total = sum(float(i.price) for i in items)

        result.append({
            "id": inv.id, 
            "invoice_number": inv.invoice_number or inv.id[:8].upper(), 
            "patient_name": patient.name if patient else "Unknown",
            "total_amount": total, 
            "status": inv.status,
            "payment_method": inv.payment_method, 
            "created_at": inv.created_at
        })
    return result

@app.get("/api/v1/invoices/{invoice_id}/lab-report")
def print_lab_report(invoice_id: str, db: Session = Depends(get_db), user: dict = Depends(require_role("admin", "receptionist", "lab_technician"))):
    """Clinical lab report — for the doctor. No billing info."""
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
            "reference_range": result.reference_range if (result and result.reference_range) else (test.reference_range if test else ""),
            "interpretation": test.interpretation if test else ""
        })

    file_path = generate_lab_report(patient, invoice, results_data)
    return FileResponse(
        path=file_path,
        filename=f"{patient.lab_number}_lab_report.pdf",
        media_type="application/pdf",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"}
    )


@app.get("/api/v1/invoices/{invoice_id}/receipt")
def print_receipt(invoice_id: str, db: Session = Depends(get_db), user: dict = Depends(require_role("admin", "receptionist"))):
    """Financial receipt — for the patient. No lab results."""
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice: raise HTTPException(404, "Invoice not found")
    patient = db.query(Patient).filter(Patient.id == invoice.patient_id).first()

    items = db.query(InvoiceItem).filter(InvoiceItem.invoice_id == invoice_id).all()
    items_with_prices = []
    for item in items:
        test = db.query(Test).filter(Test.id == item.test_id).first()
        items_with_prices.append({
            "test_name": test.name if test else "Unknown",
            "price": float(item.price),
        })

    file_path = generate_receipt(patient, invoice, items_with_prices)
    return FileResponse(
        path=file_path,
        filename=f"{patient.lab_number}_receipt.pdf",
        media_type="application/pdf",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"}
    )

@app.get("/api/v1/dashboard/stats")
def get_dashboard_stats(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    today = datetime.now(timezone.utc).date()
    day_start = datetime.combine(today, time.min, tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)
    patients_today = db.query(Patient).filter(Patient.created_at >= day_start, Patient.created_at < day_end).count()
    revenue_query = db.query(Invoice).filter(Invoice.created_at >= day_start, Invoice.created_at < day_end, Invoice.status == "completed", Invoice.payment_method.isnot(None)).all()
    revenue_today = sum([float(inv.total_amount) for inv in revenue_query])
    pending_orders = db.query(Invoice).filter(Invoice.status == "pending_results").count()

    # Last 7 days revenue (including today)
    weekly = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        d_start = datetime.combine(d, time.min, tzinfo=timezone.utc)
        d_end = d_start + timedelta(days=1)
        rows = db.query(Invoice).filter(
            Invoice.created_at >= d_start, Invoice.created_at < d_end,
            Invoice.status == "completed", Invoice.payment_method.isnot(None)
        ).all()
        daily_total = sum(float(r.total_amount) for r in rows)
        weekly.append({"date": d.strftime("%a %d"), "revenue": daily_total})

    return {
        "patients_today": patients_today,
        "revenue_today": revenue_today,
        "pending_invoices": pending_orders,
        "pending_appointments": db.query(Appointment).count(),
        "weekly_revenue": weekly,
    }

@app.get("/api/v1/settings")
def get_settings(db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    row = db.query(LabSettings).filter(LabSettings.id == "main").first()
    if not row:
        row = LabSettings(
            id="main",
            lab_name="ELVICARE DIAGNOSTIC LABORATORY",
            phone="Fortis Suites, Upper Hill. 0714442952",
            doctor_name="Dr. Elijah Sukano",
            doctor_title="Lab Technician",
        )
        db.add(row); db.commit(); db.refresh(row)
    return {
        "lab_name": row.lab_name,
        "phone": row.phone,
        "doctor_name": row.doctor_name,
        "doctor_title": row.doctor_title,
    }

@app.post("/api/v1/settings")
def save_settings(settings: SettingsModel, db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    row = db.query(LabSettings).filter(LabSettings.id == "main").first()
    if not row:
        row = LabSettings(id="main")
        db.add(row)
    row.lab_name = settings.lab_name
    row.phone = settings.phone
    row.doctor_name = settings.doctor_name or row.doctor_name
    row.doctor_title = settings.doctor_title or row.doctor_title
    db.commit()
    return {"message": "Settings updated"}


class AppointmentCreate(BaseModel):
    patient_name: str
    phone: Optional[str] = None
    date: str
    time: str
    notes: Optional[str] = None

@app.post("/api/v1/appointments")
def create_appointment(appt: AppointmentCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    new_appt = Appointment(
        patient_name=appt.patient_name,
        phone=appt.phone,
        date=appt.date,
        time=appt.time,
        notes=appt.notes,
        status="Scheduled"
    )
    db.add(new_appt)
    db.commit()
    db.refresh(new_appt)
    return {"message": "Appointment booked successfully", "id": new_appt.id}

@app.delete("/api/v1/appointments/{appt_id}")
def delete_appointment(appt_id: str, db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    appt = db.query(Appointment).filter(Appointment.id == appt_id).first()
    if not appt:
        raise HTTPException(404, "Appointment not found")
    db.delete(appt)
    db.commit()
    return {"message": "Appointment deleted"}


@app.put("/api/v1/appointments/{appt_id}")
def update_appointment(appt_id: str, appt: AppointmentCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    existing = db.query(Appointment).filter(Appointment.id == appt_id).first()
    if not existing:
        raise HTTPException(404, "Appointment not found")
    existing.patient_name = appt.patient_name
    existing.phone = appt.phone
    existing.date = appt.date
    existing.time = appt.time
    existing.notes = appt.notes
    db.commit()
    return {"message": "Appointment updated"}


@app.get("/api/v1/appointments")
def get_appointments(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    return db.query(Appointment).order_by(Appointment.date, Appointment.time).all()




@app.get("/api/v1/analytics")
def get_analytics(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    total_patients = db.query(Patient).count()
    total_revenue_query = db.query(func.sum(Invoice.total_amount)).filter(Invoice.status == "completed", Invoice.payment_method.isnot(None)).scalar()
    total_revenue = float(total_revenue_query) if total_revenue_query else 0.0
    total_tests = db.query(Result).count()
    
    invoices = db.query(Invoice).filter(Invoice.status == "completed").all()
    monthly_data = {}
    top_tests = {}
    
    if invoices:
        inv_ids = [i.id for i in invoices]
        all_items = db.query(InvoiceItem).filter(InvoiceItem.invoice_id.in_(inv_ids)).all()
        test_ids = list({it.test_id for it in all_items})
        tests_by_id = {t.id: t for t in db.query(Test).filter(Test.id.in_(test_ids)).all()}
        items_by_invoice = {}
        for it in all_items:
            items_by_invoice.setdefault(it.invoice_id, []).append(it)
        for inv in invoices:
            if inv.created_at:
                month_str = inv.created_at.strftime("%b %Y")
                monthly_data[month_str] = monthly_data.get(month_str, 0) + float(inv.total_amount)
                for item in items_by_invoice.get(inv.id, []):
                    t = tests_by_id.get(item.test_id)
                    if t:
                        top_tests[t.name] = top_tests.get(t.name, 0) + 1

    sorted_tests = dict(sorted(top_tests.items(), key=lambda item: item[1], reverse=True))

    return {
        "total_patients": total_patients,
        "total_revenue": total_revenue,
        "total_tests": total_tests,
        "monthly_revenue": monthly_data,
        "top_tests": sorted_tests
    }


@app.delete("/api/v1/invoices/{invoice_id}")
def cancel_order(invoice_id: str, db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice: raise HTTPException(404, "Order not found")
    
    # Delete associated items and results first
    db.query(InvoiceItem).filter(InvoiceItem.invoice_id == invoice_id).delete()
    db.query(Result).filter(Result.invoice_id == invoice_id).delete()
    db.delete(invoice)
    db.commit()
    return {"message": "Order cancelled"}


import csv
from io import StringIO
from fastapi.responses import StreamingResponse

@app.get("/api/v1/reports/export-csv")
def export_csv(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    invoices = db.query(Invoice).filter(Invoice.status == "completed").all()
    
    def iter_csv():
        data = StringIO()
        writer = csv.writer(data)
        writer.writerow(["Invoice ID", "Date", "Patient Name", "Amount (KES)", "Status"])
        yield data.getvalue()
        data.seek(0)
        data.truncate(0)

        for inv in invoices:
            patient = db.query(Patient).filter(Patient.id == inv.patient_id).first()
            date_str = inv.created_at.strftime('%Y-%m-%d') if inv.created_at else "N/A"
            writer.writerow([str(inv.id)[:8].upper(), date_str, patient.name if patient else "Unknown", inv.total_amount, inv.status])
            yield data.getvalue()
            data.seek(0)
            data.truncate(0)

    return StreamingResponse(iter_csv(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=elvicare_revenue.csv"})





@app.put("/api/v1/patients/{patient_id}")
def update_patient(patient_id: str, patient: PatientCreate, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    db_patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not db_patient: raise HTTPException(404, "Patient not found")
    db_patient.name = patient.name
    db_patient.age = patient.age
    db_patient.gender = patient.gender
    db_patient.phone = patient.phone
    db.commit()
    return db_patient

@app.delete("/api/v1/patients/{patient_id}")
def delete_patient(patient_id: str, db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    db_patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not db_patient: raise HTTPException(404, "Patient not found")
    inv_count = db.query(Invoice).filter(Invoice.patient_id == patient_id).count()
    if inv_count > 0:
        raise HTTPException(400, f"Cannot delete: {inv_count} invoice(s) exist. Cancel them first.")
    db.delete(db_patient)
    db.commit()
    return {"message": "Patient deleted"}


@app.get("/api/v1/patients/{patient_id}/history")
def get_patient_history(patient_id: str, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(404, "Patient not found")
    invoices = db.query(Invoice).filter(Invoice.patient_id == patient_id).order_by(Invoice.created_at.desc()).all()
    if not invoices:
        return {"patient_id": patient_id, "history": []}
    inv_ids = [i.id for i in invoices]
    all_items = db.query(InvoiceItem).filter(InvoiceItem.invoice_id.in_(inv_ids)).all()
    all_results = db.query(Result).filter(Result.invoice_id.in_(inv_ids)).all()
    test_ids = list({it.test_id for it in all_items})
    tests_by_id = {t.id: t for t in db.query(Test).filter(Test.id.in_(test_ids)).all()}
    results_by_key = {(r.invoice_id, r.test_id): r for r in all_results}
    items_by_invoice = {}
    for it in all_items:
        items_by_invoice.setdefault(it.invoice_id, []).append(it)
    history = []
    for inv in invoices:
        tests = []
        for item in items_by_invoice.get(inv.id, []):
            test = tests_by_id.get(item.test_id)
            result = results_by_key.get((inv.id, item.test_id))
            tests.append({
                "test_name": test.name if test else "Unknown",
                "result": result.result_value if result else "Pending",
                "reference": (result.reference_range if (result and result.reference_range) else (test.reference_range if test else "")),
                "interpretation": test.interpretation if test else ""
            })
        history.append({
            "invoice_id": inv.id,
            "invoice_number": inv.invoice_number,
            "date": inv.created_at.strftime("%Y-%m-%d %H:%M") if inv.created_at else "N/A",
            "status": inv.status,
            "payment_method": inv.payment_method or "N/A",
            "total_amount": float(inv.total_amount),
            "tests": tests
        })
    return {"patient_id": patient_id, "history": history}

from fastapi.responses import FileResponse

# Serve the Admin System explicitly
@app.get("/admin")
def serve_admin():
    # We can't check localStorage here, so we serve the admin shell.
    # The JS inside admin.html will immediately redirect to /login if no token exists.
    return FileResponse(
        "app/frontend/admin.html",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
    )

@app.get("/login")
def serve_login():
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/admin", status_code=302)

# Mount the assets for the admin panel (logo, css, etc.)
app.mount("/assets", StaticFiles(directory="website"), name="assets")
