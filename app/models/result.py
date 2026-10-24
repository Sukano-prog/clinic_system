import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey
from sqlalchemy import String
from sqlalchemy.sql import func
from app.database import Base

class Result(Base):
    __tablename__ = "results"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    invoice_id = Column(String(36), ForeignKey("invoices.id"), nullable=False)
    test_id = Column(String(36), ForeignKey("tests.id"), nullable=False)
    result_value = Column(String(255), nullable=False)
    reference_range = Column(String(255), nullable=True)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())
