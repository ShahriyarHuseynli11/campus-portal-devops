import logging
import math
import os
import socket
import time
from contextlib import asynccontextmanager
from typing import List

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, check_db_connection, engine, get_db
from app.metrics import (
    APP_BUILD_INFO,
    COURSES_TOTAL_GAUGE,
    DB_UP_GAUGE,
    ENROLLMENTS_TOTAL_GAUGE,
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_TOTAL,
    VISITS_TOTAL_GAUGE,
)
from app.models import Course, PortalCounter
from app.schemas import CourseCreate, CourseResponse, InfoResponse, PortalStatsResponse

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("campus-portal-backend")

APP_VERSION = os.getenv("APP_VERSION", "v1.0.0")
APP_ENV = os.getenv("APP_ENV", "production")
POD_NAME = os.getenv("POD_NAME", socket.gethostname())
RELEASE_BANNER = os.getenv(
    "RELEASE_BANNER", "Fall Semester Registration Open — Kubernetes Go-Live"
)

SEED_COURSES = [
    {
        "code": "CS401",
        "title": "DevOps & Cloud-Native Engineering",
        "instructor": "Dr. Elvin Aliyev",
        "department": "Computer Science",
        "credits": 4,
        "enrolled": 28,
        "capacity": 40,
        "description": "CI/CD pipelines, containers, Ansible automation, Kubernetes orchestration, and Prometheus/Grafana observability.",
    },
    {
        "code": "CS315",
        "title": "Distributed Systems & Microservices",
        "instructor": "Prof. Leyla Mammadova",
        "department": "Computer Science",
        "credits": 3,
        "enrolled": 34,
        "capacity": 45,
        "description": "Consensus algorithms, fault tolerance, service discovery, and resilient container architectures.",
    },
    {
        "code": "SE210",
        "title": "Database Systems & High Availability",
        "instructor": "Dr. Kamran Huseynov",
        "department": "Software Engineering",
        "credits": 3,
        "enrolled": 22,
        "capacity": 35,
        "description": "Relational modeling, PostgreSQL administration, persistent storage, and backup/recovery strategies.",
    },
    {
        "code": "CYB302",
        "title": "Container & Cluster Security",
        "instructor": "Dr. Nigar Hasanova",
        "department": "Cybersecurity",
        "credits": 3,
        "enrolled": 19,
        "capacity": 30,
        "description": "Supply-chain vulnerability scanning with Trivy, Kubernetes NetworkPolicies, RBAC, and pod hardening.",
    },
]


def init_database() -> None:
    """Create database tables and seed initial courses idempotently."""
    for attempt in range(1, 6):
        try:
            Base.metadata.create_all(bind=engine)
            db = SessionLocal()
            try:
                counter = db.get(PortalCounter, "visits")
                if counter is None:
                    try:
                        db.add(PortalCounter(key="visits", value=0))
                        db.commit()
                    except IntegrityError:
                        db.rollback()

                existing_count = db.query(func.count(Course.id)).scalar() or 0
                if existing_count == 0:
                    for item in SEED_COURSES:
                        try:
                            db.add(Course(**item))
                            db.commit()
                        except IntegrityError:
                            db.rollback()
                logger.info("Database initialized successfully (attempt %d)", attempt)
                return
            finally:
                db.close()
        except SQLAlchemyError as exc:
            logger.warning(
                "Database not ready yet (attempt %d/5): %s", attempt, str(exc)
            )
            time.sleep(2)


def refresh_business_metrics() -> bool:
    """Refresh Prometheus gauges reflecting live DB health and portal counters."""
    db_ok = check_db_connection()
    DB_UP_GAUGE.set(1 if db_ok else 0)
    if not db_ok:
        return False
    db = SessionLocal()
    try:
        course_count = db.query(func.count(Course.id)).scalar() or 0
        enrollments = db.query(func.coalesce(func.sum(Course.enrolled), 0)).scalar() or 0
        counter = db.get(PortalCounter, "visits")
        visits = counter.value if counter else 0
        COURSES_TOTAL_GAUGE.set(course_count)
        ENROLLMENTS_TOTAL_GAUGE.set(enrollments)
        VISITS_TOTAL_GAUGE.set(visits)
        return True
    except SQLAlchemyError:
        DB_UP_GAUGE.set(0)
        return False
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    APP_BUILD_INFO.info(
        {"version": APP_VERSION, "environment": APP_ENV, "pod": POD_NAME}
    )
    init_database()
    refresh_business_metrics()
    yield


app = FastAPI(
    title="Student Campus Portal API",
    version=APP_VERSION,
    description="Backend API for the University Student Campus Portal",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def prometheus_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start
    endpoint = request.url.path
    # Normalize parameterized course paths to avoid high-cardinality Prometheus labels
    if endpoint.startswith("/api/courses/") and endpoint.endswith("/enroll"):
        endpoint = "/api/courses/{id}/enroll"
    elif endpoint.startswith("/api/courses/"):
        endpoint = "/api/courses/{id}"

    if endpoint != "/metrics":
        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            endpoint=endpoint,
            status_code=str(response.status_code),
        ).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=request.method,
            endpoint=endpoint,
        ).observe(duration)

    response.headers["X-App-Version"] = APP_VERSION
    response.headers["X-Pod-Name"] = POD_NAME
    return response


@app.get("/api/health", tags=["Health"])
def liveness_probe():
    """Liveness probe — confirms the FastAPI process is alive."""
    return {"status": "ok", "version": APP_VERSION, "pod": POD_NAME}


@app.get("/api/ready", tags=["Health"])
def readiness_probe():
    """Readiness probe — confirms PostgreSQL connectivity before serving traffic."""
    if not check_db_connection():
        DB_UP_GAUGE.set(0)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection unavailable",
        )
    DB_UP_GAUGE.set(1)
    return {"status": "ready", "database": "connected", "version": APP_VERSION, "pod": POD_NAME}


@app.get("/api/info", response_model=InfoResponse, tags=["System"])
def system_info():
    db_ok = check_db_connection()
    DB_UP_GAUGE.set(1 if db_ok else 0)
    return InfoResponse(
        service="campus-portal-backend",
        app_version=APP_VERSION,
        pod_name=POD_NAME,
        db_connected=db_ok,
        environment=APP_ENV,
        note=RELEASE_BANNER,
    )


@app.get("/api/courses", response_model=List[CourseResponse], tags=["Courses"])
def list_courses(
    department: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(Course)
    if department:
        query = query.filter(Course.department.ilike(f"%{department}%"))
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            (Course.code.ilike(pattern))
            | (Course.title.ilike(pattern))
            | (Course.instructor.ilike(pattern))
        )
    return query.order_by(Course.id.asc()).all()


@app.post(
    "/api/courses",
    response_model=CourseResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Courses"],
)
def create_course(payload: CourseCreate, db: Session = Depends(get_db)):
    normalized_code = payload.code.strip().upper()
    existing = db.query(Course).filter(Course.code == normalized_code).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Course with code '{normalized_code}' already exists",
        )

    course = Course(
        code=normalized_code,
        title=payload.title.strip(),
        instructor=payload.instructor.strip(),
        department=payload.department.strip(),
        credits=payload.credits,
        capacity=payload.capacity,
        description=payload.description.strip(),
        enrolled=0,
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    refresh_business_metrics()
    return course


@app.post("/api/courses/{course_id}/enroll", response_model=CourseResponse, tags=["Courses"])
def enroll_in_course(course_id: int, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    if course.enrolled >= course.capacity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course capacity reached",
        )
    course.enrolled += 1
    db.commit()
    db.refresh(course)
    refresh_business_metrics()
    return course


@app.delete("/api/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Courses"])
def delete_course(course_id: int, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    db.delete(course)
    db.commit()
    refresh_business_metrics()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/stats", response_model=PortalStatsResponse, tags=["Stats"])
def get_stats(
    increment: bool = Query(default=True, description="Increment persisted visit counter"),
    db: Session = Depends(get_db),
):
    counter = db.get(PortalCounter, "visits")
    if counter is None:
        counter = PortalCounter(key="visits", value=0)
        db.add(counter)
        db.flush()
    if increment:
        counter.value += 1
        db.commit()
        db.refresh(counter)

    total_courses = db.query(func.count(Course.id)).scalar() or 0
    total_enrollments = db.query(func.coalesce(func.sum(Course.enrolled), 0)).scalar() or 0

    VISITS_TOTAL_GAUGE.set(counter.value)
    COURSES_TOTAL_GAUGE.set(total_courses)
    ENROLLMENTS_TOTAL_GAUGE.set(total_enrollments)

    return PortalStatsResponse(
        visits=counter.value,
        total_courses=total_courses,
        total_enrollments=total_enrollments,
        app_version=APP_VERSION,
        pod_name=POD_NAME,
    )


@app.get("/api/stress", tags=["Testing"])
def cpu_stress(seconds: float = Query(default=2.0, ge=0.1, le=10.0)):
    """Controlled CPU workload endpoint for HPA autoscaling & CPU alert demos."""
    end_time = time.perf_counter() + seconds
    accumulator = 0.0
    i = 1
    while time.perf_counter() < end_time:
        accumulator += math.sqrt(i)
        i += 1
    return {
        "status": "completed",
        "duration_seconds": seconds,
        "iterations": i,
        "checksum": round(accumulator, 2),
        "pod": POD_NAME,
    }


@app.get("/metrics", include_in_schema=False)
def metrics():
    """Prometheus scrape endpoint."""
    refresh_business_metrics()
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
