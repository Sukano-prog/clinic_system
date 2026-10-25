import uuid
from sqlalchemy import Column, String, Integer, DateTime
from sqlalchemy import String
from sqlalchemy.sql import func
from app.database import Base

class Patient(Base):
    __tablename__ = "patients"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    lab_number = Column(String(50), unique=True, nullable=False, index=True)
    id_number = Column(String(50), unique=True, nullable=True)
    name = Column(String(100), nullable=False)
    age = Column(Integer, nullable=True)
    gender = Column(String(10), nullable=True)
    phone = Column(String(20), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
