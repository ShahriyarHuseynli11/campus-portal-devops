const elements = {
  banner: document.getElementById("release-banner"),
  badgeVersion: document.getElementById("badge-version"),
  badgeDb: document.getElementById("badge-db"),
  statCourses: document.getElementById("stat-courses"),
  statEnrollments: document.getElementById("stat-enrollments"),
  statVisits: document.getElementById("stat-visits"),
  fePod: document.getElementById("fe-pod"),
  bePod: document.getElementById("be-pod"),
  footerFeVersion: document.getElementById("footer-fe-version"),
  footerBeVersion: document.getElementById("footer-be-version"),
  coursesList: document.getElementById("courses-list"),
  searchInput: document.getElementById("search-input"),
  refreshBtn: document.getElementById("btn-refresh"),
  livePollBtn: document.getElementById("btn-live-poll"),
  courseForm: document.getElementById("course-form"),
  alertBox: document.getElementById("alert-box"),
};

let livePollTimer = null;

function showAlert(message, type = "success") {
  elements.alertBox.textContent = message;
  elements.alertBox.className = `alert ${type}`;
  clearTimeout(showAlert._timer);
  showAlert._timer = setTimeout(() => {
    elements.alertBox.classList.add("hidden");
  }, 5000);
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text ?? "";
  return div.innerHTML;
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const errBody = await response.json();
      if (errBody.detail) detail = errBody.detail;
    } catch (_) {
      // ignore parse failure
    }
    throw new Error(detail);
  }
  if (response.status === 204) return null;
  return response.json();
}

async function loadFrontendInfo() {
  try {
    const info = await fetchJson("/frontend-info");
    elements.fePod.textContent = info.pod || "unknown";
    elements.footerFeVersion.textContent = info.version || "v1.0.0";
  } catch (_) {
    elements.fePod.textContent = "local";
    elements.footerFeVersion.textContent = "v1.0.0";
  }
}

async function loadSystemInfo() {
  try {
    const info = await fetchJson("/api/info");
    elements.banner.textContent = info.note || "University Student Campus Portal";
    elements.badgeVersion.textContent = info.app_version;
    elements.bePod.textContent = info.pod_name;
    elements.footerBeVersion.textContent = info.app_version;

    if (info.db_connected) {
      elements.badgeDb.textContent = "DB: Connected";
      elements.badgeDb.className = "badge badge-status ok";
    } else {
      elements.badgeDb.textContent = "DB: Disconnected";
      elements.badgeDb.className = "badge badge-status err";
    }
  } catch (err) {
    elements.badgeDb.textContent = "API: Unreachable";
    elements.badgeDb.className = "badge badge-status err";
    elements.bePod.textContent = "unavailable";
    throw err;
  }
}

async function loadStats(incrementVisit = false) {
  const stats = await fetchJson(`/api/stats?increment=${incrementVisit ? "true" : "false"}`);
  elements.statCourses.textContent = stats.total_courses;
  elements.statEnrollments.textContent = stats.total_enrollments;
  elements.statVisits.textContent = stats.visits;
  elements.bePod.textContent = stats.pod_name;
}

async function loadCourses() {
  const query = elements.searchInput.value.trim();
  const url = query ? `/api/courses?search=${encodeURIComponent(query)}` : "/api/courses";
  const courses = await fetchJson(url);

  if (!courses.length) {
    elements.coursesList.innerHTML = `<p class="muted">No courses match your search.</p>`;
    return;
  }

  elements.coursesList.innerHTML = courses
    .map((course) => {
      const pct = Math.min(100, Math.round((course.enrolled / Math.max(1, course.capacity)) * 100));
      const full = course.enrolled >= course.capacity;
      return `
        <article class="course-card">
          <div>
            <div class="course-top">
              <span class="course-code">${escapeHtml(course.code)}</span>
              <span class="course-credits">${course.credits} Credits</span>
            </div>
            <h3>${escapeHtml(course.title)}</h3>
            <p class="course-meta">${escapeHtml(course.instructor)} · ${escapeHtml(course.department)}</p>
          </div>
          <p class="course-desc">${escapeHtml(course.description || "No description provided.")}</p>
          <div class="progress-wrap">
            <div class="progress-label">
              <span>Enrolled</span>
              <span>${course.enrolled} / ${course.capacity} (${pct}%)</span>
            </div>
            <div class="progress-bar">
              <div class="progress-fill" style="width: ${pct}%"></div>
            </div>
          </div>
          <div class="course-actions">
            <button
              class="btn btn-primary"
              style="flex:1"
              ${full ? "disabled" : ""}
              onclick="enrollCourse(${course.id})"
            >
              ${full ? "Full" : "Enroll +1"}
            </button>
            <button class="btn btn-danger" onclick="deleteCourse(${course.id}, '${escapeHtml(course.code)}')">
              Remove
            </button>
          </div>
        </article>
      `;
    })
    .join("");
}

async function refreshAll(incrementVisit = false) {
  try {
    await loadFrontendInfo();
    await loadSystemInfo();
    await Promise.all([loadStats(incrementVisit), loadCourses()]);
  } catch (err) {
    showAlert(`Backend/Database temporarily unavailable: ${err.message}`, "error");
  }
}

window.enrollCourse = async function (courseId) {
  try {
    await fetchJson(`/api/courses/${courseId}/enroll`, { method: "POST" });
    showAlert("Student enrolled successfully (saved to PostgreSQL).");
    await refreshAll(false);
  } catch (err) {
    showAlert(err.message, "error");
  }
};

window.deleteCourse = async function (courseId, code) {
  try {
    await fetchJson(`/api/courses/${courseId}`, { method: "DELETE" });
    showAlert(`Course ${code} removed from PostgreSQL.`);
    await refreshAll(false);
  } catch (err) {
    showAlert(err.message, "error");
  }
};

elements.courseForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(elements.courseForm);
  const payload = {
    code: formData.get("code"),
    title: formData.get("title"),
    instructor: formData.get("instructor"),
    department: formData.get("department") || "Computer Science",
    credits: Number(formData.get("credits") || 3),
    capacity: Number(formData.get("capacity") || 40),
    description: formData.get("description") || "",
  };

  try {
    const created = await fetchJson("/api/courses", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    elements.courseForm.reset();
    document.getElementById("department").value = "Computer Science";
    document.getElementById("credits").value = "3";
    document.getElementById("capacity").value = "40";
    showAlert(`Course ${created.code} published and persisted in PostgreSQL!`);
    await refreshAll(false);
  } catch (err) {
    showAlert(err.message, "error");
  }
});

elements.refreshBtn.addEventListener("click", () => refreshAll(false));
elements.searchInput.addEventListener("input", () => {
  loadCourses().catch(() => {});
});

elements.livePollBtn.addEventListener("click", () => {
  if (livePollTimer) {
    clearInterval(livePollTimer);
    livePollTimer = null;
    elements.livePollBtn.textContent = "Live Watch: OFF";
    elements.livePollBtn.classList.remove("active");
  } else {
    elements.livePollBtn.textContent = "Live Watch: ON (2s)";
    elements.livePollBtn.classList.add("active");
    livePollTimer = setInterval(() => {
      loadFrontendInfo();
      loadSystemInfo().catch(() => {});
      loadStats(false).catch(() => {});
    }, 2000);
  }
});

// Initial load increments persisted visit counter once
refreshAll(true);
