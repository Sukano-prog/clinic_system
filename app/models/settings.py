from sqlalchemy import Column, String
from app.database import Base

class LabSettings(Base):
    __tablename__ = "lab_settings"
    id = Column(String(10), primary_key=True, default="main")
    lab_name = Column(String(200), nullable=False)
    phone = Column(String(100), nullable=False)
    doctor_name = Column(String(200), nullable=False)
    doctor_title = Column(String(200), nullable=False)
