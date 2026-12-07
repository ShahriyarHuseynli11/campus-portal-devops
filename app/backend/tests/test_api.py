import os

# Configure isolated SQLite database for automated CI unit & API tests
os.environ["DATABASE_URL"] = "sqlite:///./test_campus_portal.db"
os.environ["APP_VERSION"] = "v1.0.0-test"
os.environ["POD_NAME"] = "backend-test-pod"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app, init_database


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    init_database()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_health_and_readiness(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.headers["X-App-Version"] == "v1.0.0-test"

    ready = client.get("/api/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] == "connected"


def test_system_info(client):
    res = client.get("/api/info")
    assert res.status_code == 200
    body = res.json()
    assert body["service"] == "campus-portal-backend"
    assert body["db_connected"] is True
    assert body["app_version"] == "v1.0.0-test"


def test_seed_courses_loaded(client):
    res = client.get("/api/courses")
    assert res.status_code == 200
    courses = res.json()
    assert len(courses) >= 4
    codes = [c["code"] for c in courses]
    assert "CS401" in codes


def test_create_enroll_and_delete_course(client):
    create_res = client.post(
        "/api/courses",
        json={
            "code": "DEV500",
            "title": "Site Reliability Engineering",
            "instructor": "Dr. Murad Karimov",
            "department": "Computer Science",
            "credits": 4,
            "capacity": 2,
            "description": "SLOs, error budgets, and chaos testing.",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["code"] == "DEV500"
    assert created["enrolled"] == 0

    # Duplicate code returns 409 Conflict
    dup_res = client.post(
        "/api/courses",
        json={
            "code": "DEV500",
            "title": "Duplicate",
            "instructor": "Someone",
        },
    )
    assert dup_res.status_code == 409

    # Enroll twice up to capacity
    course_id = created["id"]
    e1 = client.post(f"/api/courses/{course_id}/enroll")
    assert e1.status_code == 200
    assert e1.json()["enrolled"] == 1

    e2 = client.post(f"/api/courses/{course_id}/enroll")
    assert e2.status_code == 200
    assert e2.json()["enrolled"] == 2

    # Third enrollment exceeds capacity -> 400
    e3 = client.post(f"/api/courses/{course_id}/enroll")
    assert e3.status_code == 400

    # Delete course
    del_res = client.delete(f"/api/courses/{course_id}")
    assert del_res.status_code == 204


def test_visit_counter_persists(client):
    s1 = client.get("/api/stats")
    assert s1.status_code == 200
    v1 = s1.json()["visits"]

    s2 = client.get("/api/stats")
    assert s2.status_code == 200
    assert s2.json()["visits"] == v1 + 1


def test_prometheus_metrics_exposed(client):
    client.get("/api/courses")
    res = client.get("/metrics")
    assert res.status_code == 200
    text = res.text
    assert "campus_portal_http_requests_total" in text
    assert "campus_portal_db_up 1.0" in text
    assert "campus_portal_courses_total" in text


def test_cpu_stress_endpoint(client):
    res = client.get("/api/stress?seconds=0.1")
    assert res.status_code == 200
    assert res.json()["status"] == "completed"
