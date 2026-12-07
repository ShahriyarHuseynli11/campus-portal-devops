from prometheus_client import Counter, Gauge, Histogram, Info

HTTP_REQUESTS_TOTAL = Counter(
    "campus_portal_http_requests_total",
    "Total HTTP requests handled by Campus Portal backend",
    ["method", "endpoint", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "campus_portal_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

DB_UP_GAUGE = Gauge(
    "campus_portal_db_up",
    "Database connectivity status (1 = up, 0 = down)",
)

COURSES_TOTAL_GAUGE = Gauge(
    "campus_portal_courses_total",
    "Total number of courses stored in PostgreSQL",
)

ENROLLMENTS_TOTAL_GAUGE = Gauge(
    "campus_portal_enrollments_total",
    "Total number of student course enrollments",
)

VISITS_TOTAL_GAUGE = Gauge(
    "campus_portal_visits_total",
    "Total persisted portal visits",
)

APP_BUILD_INFO = Info(
    "campus_portal_app",
    "Campus Portal application version and runtime metadata",
)
