let authToken = localStorage.getItem("skillMapToken") || null;
let currentStudent = null;
let currentProgress = { summary: { total: 0, completed: 0, completion_percent: 0, total_hours: 0, completed_hours: 0 }, items: [] };
let trackerFilter = "all";

const authScreen = document.getElementById("auth-screen");
const appShell = document.getElementById("app-shell");
const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const authMessage = document.getElementById("auth-message");
const profileForm = document.getElementById("profile-form");
const profileMessage = document.getElementById("profile-message");
const chatForm = document.getElementById("chat-form");
const chatWindow = document.getElementById("chat-window");
const chatMessage = document.getElementById("chat-message");

function setMsg(el, text, isError = false) {
  el.textContent = text;
  el.classList.toggle("is-error", isError);
}

function addBubble(text, role) {
  const bubble = document.createElement("div");
  bubble.className = `chat-bubble ${role === "user" ? "user-bubble" : "assistant-bubble"}`;
  bubble.textContent = text;
  chatWindow.appendChild(bubble);
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

async function api(url, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (authToken) headers["Authorization"] = `Bearer ${authToken}`;
  const response = await fetch(url, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && authToken) clearSession();
    throw new Error(data.detail || "Request failed");
  }
  return data;
}

// Auth tabs
function setAuthTab(tabName) {
  document.querySelectorAll("[data-auth-tab]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.authTab === tabName);
  });
  loginForm.classList.toggle("hidden", tabName !== "login");
  registerForm.classList.toggle("hidden", tabName !== "register");
  setMsg(authMessage, "");
}

document.querySelectorAll("[data-auth-tab]").forEach((btn) => {
  btn.addEventListener("click", () => setAuthTab(btn.dataset.authTab));
});

// View switching inside workspace
function switchView(viewName) {
  document.querySelectorAll(".view-section").forEach((sec) => {
    sec.classList.toggle("hidden", sec.id !== `view-${viewName}`);
  });
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});
document.querySelectorAll("[data-go]").forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.go));
});

function applyStudentToUI(student) {
  currentStudent = student;
  authScreen.classList.add("hidden");
  appShell.classList.remove("hidden");

  for (const [key, value] of Object.entries(student)) {
    if (profileForm.elements[key]) profileForm.elements[key].value = value ?? "";
  }
  document.getElementById("welcome-title").textContent = `Welcome, ${student.full_name}`;
  document.getElementById("sidebar-user-name").textContent = student.full_name;
  document.getElementById("sidebar-user-goal").textContent = student.career_goal || "Career goal not set";
  document.getElementById("gap-role-input").value = student.career_goal || "";
  document.getElementById("roadmap-role").value = student.career_goal || "";
  if (student.career_goal && !document.getElementById("job-skill").value) {
    document.getElementById("job-skill").value = student.career_goal;
  }
}

function clearSession() {
  authToken = null;
  currentStudent = null;
  localStorage.removeItem("skillMapToken");
  appShell.classList.add("hidden");
  authScreen.classList.remove("hidden");
  profileForm.reset();
  chatWindow.replaceChildren();
}

document.getElementById("logout-btn").addEventListener("click", () => {
  clearSession();
  setMsg(authMessage, "Signed out.");
});

async function loadAuthenticatedData() {
  await Promise.all([
    loadLatestSkillGap(),
    loadRoadmaps(),
    loadProgress(),
    loadChatHistory(),
    loadCheckpointState(),
  ]);
}

async function handleAuthSuccess(res, autoAnalyze = false) {
  authToken = res.access_token;
  localStorage.setItem("skillMapToken", authToken);
  applyStudentToUI(res.student);
  switchView("overview");
  setMsg(authMessage, "");
  await loadAuthenticatedData();
  if (autoAnalyze && (res.student.career_goal || res.student.skills)) {
    await runSkillGapAnalysis();
  }
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  setMsg(authMessage, "Signing in...");
  const payload = Object.fromEntries(new FormData(loginForm).entries());
  try {
    const res = await api("/api/auth/login", { method: "POST", body: JSON.stringify(payload) });
    await handleAuthSuccess(res);
  } catch (err) {
    setMsg(authMessage, err.message, true);
  }
});

document.getElementById("demo-login-btn").addEventListener("click", async () => {
  setMsg(authMessage, "Signing in as demo student Aarav...");
  try {
    const res = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email: "aarav.student@example.com", password: "Student@123" }),
    });
    await handleAuthSuccess(res);
  } catch (err) {
    setMsg(authMessage, err.message, true);
  }
});

registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  setMsg(authMessage, "Creating account...");
  const payload = Object.fromEntries(new FormData(registerForm).entries());
  try {
    const res = await api("/api/auth/register", { method: "POST", body: JSON.stringify(payload) });
    await handleAuthSuccess(res, true);
  } catch (err) {
    setMsg(authMessage, err.message, true);
  }
});

// Profile
profileForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const btn = document.getElementById("profile-submit-btn");
  btn.disabled = true;
  setMsg(profileMessage, "Saving profile...");
  const payload = Object.fromEntries(new FormData(profileForm).entries());
  delete payload.email;

  try {
    const student = await api("/api/profile", { method: "PUT", body: JSON.stringify(payload) });
    applyStudentToUI(student);
    await runSkillGapAnalysis();
    setMsg(profileMessage, "Profile saved and skill-gap readiness refreshed.");
  } catch (err) {
    setMsg(profileMessage, err.message, true);
  } finally {
    btn.disabled = false;
  }
});

// Skill-Gap Scoring
function renderSkillGap(assessment) {
  const container = document.getElementById("skill-gap-results");
  container.replaceChildren();

  if (!assessment) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = 'Click "Analyze skill gap" to see your score, matched skills, and priority gaps.';
    container.append(p);
    return;
  }

  document.getElementById("stat-readiness").textContent = `${assessment.readiness_score}%`;
  document.getElementById("stat-readiness-role").textContent = assessment.target_role;

  const banner = document.createElement("div");
  banner.className = "score-banner";
  const left = document.createElement("div");
  const title = document.createElement("strong");
  title.textContent = `${assessment.target_role} Readiness`;
  const summary = document.createElement("p");
  summary.className = "muted";
  summary.style.margin = "4px 0 0";
  summary.textContent = assessment.summary;
  left.append(title, summary);

  const score = document.createElement("div");
  score.className = "score-value";
  score.textContent = `${assessment.readiness_score}%`;
  banner.append(left, score);
  container.append(banner);

  if (assessment.matched_skills.length) {
    const label = document.createElement("strong");
    label.style.fontSize = "12px";
    label.textContent = `Matched skills (${assessment.matched_skills.length})`;
    const group = document.createElement("div");
    group.className = "pill-group";
    assessment.matched_skills.forEach((m) => {
      const pill = document.createElement("span");
      pill.className = "skill-pill";
      pill.textContent = `${m.skill} · ${m.category}`;
      group.append(pill);
    });
    container.append(label, group);
  }

  if (assessment.missing_skills.length) {
    const label = document.createElement("strong");
    label.style.fontSize = "12px";
    label.textContent = `Priority gaps (${assessment.missing_skills.length})`;
    container.append(label);

    assessment.missing_skills.forEach((m) => {
      const card = document.createElement("div");
      card.className = "missing-card";
      const info = document.createElement("div");
      const name = document.createElement("strong");
      name.style.fontSize = "12px";
      name.textContent = m.skill;
      const reason = document.createElement("p");
      reason.textContent = m.reason;
      info.append(name, reason);

      const badge = document.createElement("span");
      badge.className = `badge badge-${m.priority.toLowerCase()}`;
      badge.textContent = `${m.priority} priority`;
      card.append(info, badge);
      container.append(card);
    });
  }
}

async function runSkillGapAnalysis() {
  const msg = document.getElementById("gap-message");
  const btn = document.getElementById("gap-submit-btn");
  btn.disabled = true;
  setMsg(msg, "Analyzing your skills...");
  const targetRole = document.getElementById("gap-role-input").value.trim() || null;
  try {
    const assessment = await api("/api/skill-gap/analyze", {
      method: "POST",
      body: JSON.stringify({ target_role: targetRole }),
    });
    renderSkillGap(assessment);
    setMsg(msg, "Skill-gap assessment saved.");
  } catch (err) {
    setMsg(msg, err.message, true);
  } finally {
    btn.disabled = false;
  }
}

async function loadLatestSkillGap() {
  try {
    const data = await api("/api/skill-gap/latest");
    renderSkillGap(data.latest);
  } catch {
    // ignore
  }
}

document.getElementById("skill-gap-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  await runSkillGapAnalysis();
});

// Roadmap Generator
function renderRoadmap(roadmap) {
  const container = document.getElementById("roadmap-results");
  container.replaceChildren();

  if (!roadmap) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "Your phased roadmap will appear here.";
    container.append(p);
    return;
  }

  const header = document.createElement("div");
  header.className = "score-banner";
  const info = document.createElement("div");
  const title = document.createElement("strong");
  title.textContent = `${roadmap.target_role} · ${roadmap.timeline_weeks}-Week Plan (${roadmap.source})`;
  const summary = document.createElement("p");
  summary.className = "muted";
  summary.style.margin = "4px 0 0";
  summary.textContent = roadmap.summary;
  info.append(title, summary);
  header.append(info);
  container.append(header);

  roadmap.phases.forEach((p) => {
    const card = document.createElement("div");
    card.className = "phase-card";
    const head = document.createElement("div");
    head.className = "phase-head";
    const pTitle = document.createElement("strong");
    pTitle.style.fontSize = "13px";
    pTitle.textContent = p.phase;
    const weeks = document.createElement("span");
    weeks.className = "phase-weeks";
    weeks.textContent = p.weeks;
    head.append(pTitle, weeks);

    const goal = document.createElement("div");
    goal.className = "muted";
    goal.textContent = p.goal;

    const list = document.createElement("ul");
    list.className = "phase-milestones";
    p.milestones.forEach((m) => {
      const li = document.createElement("li");
      li.textContent = `${m.title}${m.skill_tag ? ` [${m.skill_tag}]` : ""} (${m.estimated_hours}h)`;
      list.append(li);
    });
    card.append(head, goal, list);
    container.append(card);
  });

  if (roadmap.capstone_project) {
    const cap = document.createElement("div");
    cap.className = "phase-card";
    const capTitle = document.createElement("strong");
    capTitle.style.fontSize = "12px";
    capTitle.textContent = "Capstone project";
    const capText = document.createElement("p");
    capText.className = "muted";
    capText.style.margin = "5px 0 0";
    capText.textContent = roadmap.capstone_project;
    cap.append(capTitle, capText);
    container.append(cap);
  }
}

async function loadRoadmaps() {
  try {
    const list = await api("/api/roadmap");
    renderRoadmap(list[0] || null);
  } catch {
    // ignore
  }
}

document.getElementById("roadmap-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const msg = document.getElementById("roadmap-message");
  const btn = document.getElementById("roadmap-submit-btn");
  btn.disabled = true;
  setMsg(msg, "Generating personalized AI roadmap...");

  try {
    const roadmap = await api("/api/roadmap/generate", {
      method: "POST",
      body: JSON.stringify({
        target_role: document.getElementById("roadmap-role").value.trim() || null,
        timeline_weeks: Number(document.getElementById("roadmap-weeks").value) || 8,
        focus_notes: document.getElementById("roadmap-notes").value.trim(),
        sync_to_tracker: document.getElementById("roadmap-sync").checked,
      }),
    });
    renderRoadmap(roadmap);
    await Promise.all([loadProgress(), loadLatestSkillGap()]);
    setMsg(msg, "Roadmap generated!");
  } catch (err) {
    setMsg(msg, err.message, true);
  } finally {
    btn.disabled = false;
  }
});

// Learning Progress Tracker
document.querySelectorAll("#tracker-filters [data-filter]").forEach((btn) => {
  btn.addEventListener("click", () => {
    trackerFilter = btn.dataset.filter;
    document.querySelectorAll("#tracker-filters [data-filter]").forEach((b) => {
      b.classList.toggle("active", b.dataset.filter === trackerFilter);
    });
    renderProgress(currentProgress);
  });
});

function renderProgress(progressData) {
  currentProgress = progressData;
  const { summary, items } = progressData;
  document.getElementById("stat-progress").textContent = `${summary.completed} / ${summary.total}`;
  document.getElementById("stat-progress-hours").textContent =
    `${summary.completed_hours} / ${summary.total_hours} hrs (${summary.completion_percent}%)`;
  document.getElementById("tracker-percent-badge").textContent = `${summary.completion_percent}%`;
  document.getElementById("tracker-bar").style.width = `${summary.completion_percent}%`;

  const listEl = document.getElementById("tracker-list");
  listEl.replaceChildren();

  const filtered = trackerFilter === "all"
    ? items
    : items.filter((item) => item.status === trackerFilter);

  if (!filtered.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = items.length
      ? "No milestones in this filter."
      : "No milestones yet. Generate a roadmap or add one above.";
    listEl.append(p);
    return;
  }

  filtered.forEach((item) => {
    const row = document.createElement("div");
    row.className = `tracker-item ${item.status === "completed" ? "is-completed" : ""}`;

    const left = document.createElement("div");
    const title = document.createElement("strong");
    title.style.fontSize = "13px";
    title.textContent = item.title;
    const meta = document.createElement("div");
    meta.className = "tracker-item-meta";
    meta.textContent = [
      item.phase,
      item.category,
      item.skill_tag ? `Skill: ${item.skill_tag}` : null,
      `${item.estimated_hours}h`,
    ].filter(Boolean).join(" · ");
    left.append(title, meta);

    const controls = document.createElement("div");
    controls.className = "tracker-controls";
    const select = document.createElement("select");
    [
      ["todo", "To Do"],
      ["in_progress", "In Progress"],
      ["completed", "Completed"],
    ].forEach(([val, label]) => {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = label;
      if (item.status === val) opt.selected = true;
      select.append(opt);
    });

    select.addEventListener("change", async () => {
      const msg = document.getElementById("tracker-message");
      try {
        const updated = await api(`/api/progress/${item.id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: select.value, sync_skill: true }),
        });
        renderProgress(updated);
        if (updated.updated_readiness_score !== null && updated.updated_readiness_score !== undefined) {
          const me = await api("/api/auth/me");
          applyStudentToUI(me);
          await loadLatestSkillGap();
          setMsg(msg, `Completed! Added "${item.skill_tag}" — readiness score is now ${updated.updated_readiness_score}%.`);
        } else {
          setMsg(msg, "Milestone updated.");
        }
      } catch (err) {
        setMsg(msg, err.message, true);
      }
    });

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "delete-btn";
    delBtn.textContent = "Remove";
    delBtn.addEventListener("click", async () => {
      try {
        const updated = await api(`/api/progress/${item.id}`, { method: "DELETE" });
        renderProgress(updated);
      } catch (err) {
        setMsg(document.getElementById("tracker-message"), err.message, true);
      }
    });

    controls.append(select, delBtn);
    row.append(left, controls);
    listEl.append(row);
  });
}

async function loadProgress() {
  try {
    const data = await api("/api/progress");
    renderProgress(data);
  } catch {
    // ignore
  }
}

document.getElementById("tracker-add-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const msg = document.getElementById("tracker-message");
  try {
    const updated = await api("/api/progress", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("tracker-title").value.trim(),
        category: document.getElementById("tracker-category").value,
        skill_tag: document.getElementById("tracker-skill-tag").value.trim(),
        estimated_hours: Number(document.getElementById("tracker-hours").value) || 4,
      }),
    });
    renderProgress(updated);
    document.getElementById("tracker-title").value = "";
    document.getElementById("tracker-skill-tag").value = "";
    setMsg(msg, "Milestone added.");
  } catch (err) {
    setMsg(msg, err.message, true);
  }
});

// Persistent LangGraph AI Chat
async function loadChatHistory() {
  try {
    const messages = await api("/api/chat/history");
    chatWindow.replaceChildren();
    if (!messages.length) {
      addBubble(
        `Hi ${currentStudent?.full_name || ""}! Ask me about skill gaps, projects, roadmaps, or internships.`,
        "assistant"
      );
      return;
    }
    messages.forEach((m) => addBubble(m.content, m.role));
  } catch {
    // ignore
  }
}

async function loadCheckpointState() {
  try {
    const state = await api("/api/chat/state");
    document.getElementById("checkpoint-pill").textContent = state.checkpoint_persisted
      ? `${state.backend.toUpperCase()} · ${state.message_count} MSGS SAVED`
      : `${state.backend.toUpperCase()} READY`;
  } catch {
    // ignore
  }
}

document.querySelectorAll(".prompt-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.getElementById("chat-input").value = chip.dataset.prompt;
    chatForm.requestSubmit();
  });
});

document.getElementById("reset-chat-btn").addEventListener("click", async () => {
  try {
    await api("/api/chat/reset", { method: "POST" });
    chatWindow.replaceChildren();
    addBubble("Started a fresh LangGraph thread. How can I help?", "assistant");
    setMsg(chatMessage, "Thread reset.");
    await loadCheckpointState();
  } catch (err) {
    setMsg(chatMessage, err.message, true);
  }
});

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = document.getElementById("chat-input");
  const btn = document.getElementById("chat-submit-btn");
  const message = input.value.trim();
  if (!message) return;

  addBubble(message, "user");
  input.value = "";
  btn.disabled = true;
  setMsg(chatMessage, "Thinking and saving to LangGraph checkpoint...");

  try {
    const result = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message }),
    });
    addBubble(result.reply, "assistant");
    setMsg(
      chatMessage,
      result.checkpoint_persisted ? `Saved in PostgreSQL (${result.thread_id}).` : ""
    );
    await loadCheckpointState();
  } catch (err) {
    addBubble(`Error: ${err.message}`, "assistant");
    setMsg(chatMessage, err.message, true);
  } finally {
    btn.disabled = false;
  }
});

// Live Jobs Search
document.getElementById("jobs-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const btn = document.getElementById("jobs-submit-btn");
  const skill = document.getElementById("job-skill").value.trim();
  const location = document.getElementById("job-location").value.trim() || "India";
  const results = document.getElementById("jobs-results");
  btn.disabled = true;
  results.textContent = "Searching live opportunities...";

  try {
    const data = await api(`/api/jobs?skill=${encodeURIComponent(skill)}&location=${encodeURIComponent(location)}`);
    document.getElementById("jobs-source-pill").textContent = (data.source || "LIVE SEARCH").toUpperCase();
    results.replaceChildren();
    if (!data.jobs.length) {
      results.textContent = "No matching listings found. Try another skill or location.";
      return;
    }
    data.jobs.forEach((job) => {
      const card = document.createElement("article");
      card.className = "job-card";
      const details = document.createElement("div");
      const title = document.createElement("strong");
      title.textContent = job.title || "Job listing";
      const info = document.createElement("p");
      info.textContent = `${job.company || "Company"} · ${job.location || location}`;
      details.append(title, info);
      card.append(details);
      if (job.apply_link) {
        const link = document.createElement("a");
        link.href = job.apply_link;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "View / Apply ↗";
        card.append(link);
      }
      results.append(card);
    });
  } catch (err) {
    results.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
});

// Student Feedback
document.getElementById("feedback-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const msg = document.getElementById("feedback-message");
  try {
    await api("/api/feedback", {
      method: "POST",
      body: JSON.stringify({
        rating: Number(document.getElementById("feedback-rating").value),
        most_useful_feature: document.getElementById("feedback-feature").value,
        comments: document.getElementById("feedback-comments").value.trim(),
      }),
    });
    document.getElementById("feedback-comments").value = "";
    setMsg(msg, "Thank you! Your feedback was saved to PostgreSQL.");
  } catch (err) {
    setMsg(msg, err.message, true);
  }
});

async function bootstrap() {
  try {
    const [health, rolesData] = await Promise.all([
      api("/api/health"),
      api("/api/skill-gap/roles"),
    ]);
    const cp = health.checkpointer || {};
    const statusText = cp.persistent ? "Postgres + LangGraph active" : "Local server active";
    document.getElementById("checkpointer-status").lastChild.textContent = ` ${statusText}`;
    document.getElementById("auth-backend-status").lastChild.textContent = ` ${statusText}`;
    document.getElementById("stat-memory").textContent = cp.persistent ? "PostgresSaver" : "MemorySaver";

    const datalist = document.getElementById("role-options");
    (rolesData.roles || []).forEach((role) => {
      const opt = document.createElement("option");
      opt.value = role;
      datalist.append(opt);
    });
  } catch {
    // ignore
  }

  if (authToken) {
    try {
      const me = await api("/api/auth/me");
      applyStudentToUI(me);
      await loadAuthenticatedData();
    } catch {
      clearSession();
    }
  }
}

bootstrap();
