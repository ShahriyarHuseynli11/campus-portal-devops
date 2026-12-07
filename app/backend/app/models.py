from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String, Text
from app.database import Base


class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(20), unique=True, nullable=False, index=True)
    title = Column(String(150), nullable=False)
    instructor = Column(String(100), nullable=False)
    department = Column(String(80), nullable=False, default="Computer Science")
    credits = Column(Integer, nullable=False, default=3)
    enrolled = Column(Integer, nullable=False, default=0)
    capacity = Column(Integer, nullable=False, default=40)
    description = Column(Text, nullable=False, default="")
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class PortalCounter(Base):
    __tablename__ = "portal_counters"

    key = Column(String(50), primary_key=True)
    value = Column(Integer, nullable=False, default=0)
