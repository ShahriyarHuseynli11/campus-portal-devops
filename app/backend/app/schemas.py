from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class CourseBase(BaseModel):
    code: str = Field(..., min_length=2, max_length=20, examples=["CS401"])
    title: str = Field(..., min_length=2, max_length=150, examples=["DevOps & Cloud Native Systems"])
    instructor: str = Field(..., min_length=2, max_length=100, examples=["Dr. Elvin Aliyev"])
    department: str = Field(default="Computer Science", max_length=80)
    credits: int = Field(default=3, ge=1, le=10)
    capacity: int = Field(default=40, ge=1, le=500)
    description: str = Field(default="", max_length=500)


class CourseCreate(CourseBase):
    pass


class CourseResponse(CourseBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    enrolled: int
    created_at: datetime


class PortalStatsResponse(BaseModel):
    visits: int
    total_courses: int
    total_enrollments: int
    app_version: str
    pod_name: str


class InfoResponse(BaseModel):
    service: str
    app_version: str
    pod_name: str
    db_connected: bool
    environment: str
    note: Optional[str] = None
