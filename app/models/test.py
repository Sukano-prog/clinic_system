import uuid
from sqlalchemy import Column, String, Numeric, Text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base

class Test(Base):
    __tablename__ = "tests"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    price = Column(Numeric(10, 2), nullable=False)
    category = Column(String(50), nullable=True)
    reference_range = Column(String(255), nullable=True) # e.g., 0 - 4 ng/ml
    interpretation = Column(Text, nullable=True) # The big paragraph of text
