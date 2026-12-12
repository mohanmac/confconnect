const state = {
  conferences: [],
  checks: [],
  notifications: [],
  credits: { marketing: 40, paper: 3 },
  user: null,
};

const pageTitles = {
  home: "Home",
  conferences: "Conferences",
  papers: "Paper Sentinel",
  marketing: "Marketing",
  notifications: "Notifications",
};
let toastTimer;

const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (character) => ({
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
}[character]));

function showToast(message) {
  const toast = document.querySelector("#toast");
  toast.textContent = message;
  toast.classList.remove("hidden");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.add("hidden"), 3600);
}

async function request(path, options = {}) {
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) {
    throw new Error(result.error || "Something went wrong. Please try again.");
  }
  return result;
}

function conferenceStatus(conference) {
  const today = new Date();
  const eventDate = new Date(`${conference.date}T00:00:00`);
  const todayStart = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  if (eventDate.getTime() < todayStart.getTime()) return "past";
  if (eventDate.toDateString() === todayStart.toDateString()) return "ongoing";
  return "upcoming";
}

function formatDate(value, options = { month: "short", day: "numeric", year: "numeric" }) {
  return new Intl.DateTimeFormat(undefined, options).format(new Date(`${value}T00:00:00`));
}

function renderState() {
  const statusCounts = { upcoming: 0, ongoing: 0, past: 0 };
  state.conferences.forEach((conference) => {
    statusCounts[conferenceStatus(conference)] += 1;
  });
  document.querySelector("#total-count").textContent = state.conferences.length;
  document.querySelector("#upcoming-count").textContent = statusCounts.upcoming;
  document.querySelector("#ongoing-count").textContent = statusCounts.ongoing;
  document.querySelector("#past-count").textContent = statusCounts.past;
  document.querySelector("#conference-total").textContent = state.conferences.length;
  const userName = state.user?.name || "Guest";
  document.querySelector("#user-name").textContent = userName;
  document.querySelector("#account-name").textContent = userName;
  document.querySelector("#account-email").textContent = state.user?.email || "Not signed in";
  document.querySelector("#account-avatar").textContent = userName === "Guest" ? "?" : userName.charAt(0).toUpperCase();
  document.querySelector("#login-screen").classList.toggle("hidden", Boolean(state.user));
  document.querySelector("#paper-credits").textContent = state.credits.paper;
  document.querySelector("#paper-credits-inline").textContent = state.credits.paper;
  document.querySelector("#marketing-credits").textContent = state.credits.marketing;
  document.querySelector("#credit-progress").style.width = `${Math.min(100, state.credits.paper / 5 * 100)}%`;

  const today = new Intl.DateTimeFormat(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(new Date());
  document.querySelector("#today-label").textContent = today.toUpperCase();
  renderUpcoming();
  renderConferences();
  renderChecks();
}

function renderUpcoming() {
  const target = document.querySelector("#upcoming-list");
  const upcoming = state.conferences.filter((item) => conferenceStatus(item) !== "past").slice(0, 3);
  if (upcoming.length === 0) {
    target.innerHTML = `<div class="empty-state"><span class="empty-illustration" aria-hidden="true">▣</span><strong>Your next big idea goes here</strong><p>Add a conference and keep its date, location, and details close at hand.</p><button class="button button-soft" type="button" data-open-conference>Add your first conference <span aria-hidden="true">→</span></button></div>`;
  } else {
    target.innerHTML = upcoming.map((conference) => `
      <article class="event-row">
        <span class="date-tile"><strong>${escapeHtml(new Date(`${conference.date}T00:00:00`).getDate())}</strong><small>${escapeHtml(formatDate(conference.date, { month: "short" }))}</small></span>
        <span class="event-info"><strong>${escapeHtml(conference.title)}</strong><small>${escapeHtml(conference.location)} · ${escapeHtml(formatDate(conference.date))}</small></span>
        <i class="event-dot" aria-label="Upcoming"></i>
      </article>`).join("");
  }
}

function renderConferences() {
  const query = document.querySelector("#conference-search").value.trim().toLowerCase();
  const conferences = state.conferences.filter((item) =>
    `${item.title} ${item.location} ${item.description}`.toLowerCase().includes(query));
  const target = document.querySelector("#conference-list");
  if (conferences.length === 0) {
    const hasQuery = query.length > 0;
    target.innerHTML = `<div class="empty-state empty-conferences"><span class="empty-illustration" aria-hidden="true">${hasQuery ? "⌕" : "▣"}</span><strong>${hasQuery ? "No matching conferences" : "Your calendar is wide open"}</strong><p>${hasQuery ? "Try another search, or clear the search box." : "Create your first event to start bringing your plans together."}</p>${hasQuery ? "" : '<button class="button button-soft" type="button" data-open-conference>Add a conference <span aria-hidden="true">→</span></button>'}</div>`;
    return;
  }
  target.innerHTML = conferences.map((conference) => `
    <article class="conference-card">
      <span class="date-tile"><strong>${escapeHtml(new Date(`${conference.date}T00:00:00`).getDate())}</strong><small>${escapeHtml(formatDate(conference.date, { month: "short" }))}</small></span>
      <span class="event-info"><strong>${escapeHtml(conference.title)}</strong><small>${escapeHtml(conference.location)} · ${escapeHtml(formatDate(conference.date))}</small>${conference.description ? `<p class="conference-description">${escapeHtml(conference.description)}</p>` : ""}</span>
      <span class="status-complete">${escapeHtml(conferenceStatus(conference))}</span>
    </article>`).join("");
}

function renderChecks() {
  const items = state.checks;
  const shortList = items.slice(0, 3);
  document.querySelector("#check-total").textContent = items.length;
  document.querySelector("#recent-checks").innerHTML = shortList.length
    ? shortList.map((check) => `
      <article class="activity-row">
        <span class="activity-symbol" aria-hidden="true">✓</span>
        <span class="activity-details"><strong>${escapeHtml(check.filename)}</strong><small>${escapeHtml(check.venue)} · ${escapeHtml(new Date(check.createdAt).toLocaleString())}</small></span>
        <span class="status-complete">Checked</span>
      </article>`).join("")
    : '<p class="activity-empty">Your paper checks will appear here when you’re ready.</p>';

  document.querySelector("#check-list").innerHTML = items.length
    ? items.map((check) => {
      const extension = escapeHtml(check.filename.split(".").pop().toUpperCase());
      const details = check.checks.map((item) => `<div class="check-item"><span>${item.passed ? "✓" : "!"}</span>${escapeHtml(item.label)} — ${escapeHtml(item.detail)}</div>`).join("");
      return `<article class="check-card"><div class="check-card-top"><span class="check-file-icon">${extension}</span><strong class="check-file-name">${escapeHtml(check.filename)}</strong><small>${escapeHtml(check.venue)} · ${escapeHtml(new Date(check.createdAt).toLocaleString())}</small></div><div class="check-items">${details}</div><p class="check-notice">${escapeHtml(check.notice)}</p></article>`;
    }).join("")
    : '<p class="activity-empty">No checks yet. Upload a PDF, DOCX, or ZIP above to begin.</p>';
}

function navigate() {
  const page = window.location.hash.slice(1) || "home";
  const activePage = Object.hasOwn(pageTitles, page) ? page : "home";
  document.querySelectorAll("[data-view]").forEach((view) => {
    view.classList.toggle("hidden", view.dataset.view !== activePage);
  });
  document.querySelectorAll(".nav-link").forEach((link) => {
    const active = link.dataset.page === activePage;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  document.querySelector("#section-name").textContent = pageTitles[activePage];
  if (window.location.hash && activePage !== page) {
    window.history.replaceState(null, "", "#home");
  }
  window.scrollTo(0, 0);
}

function openDialog(id) {
  const dialog = document.querySelector(`#${id}`);
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function closeDialog(id) {
  const dialog = document.querySelector(`#${id}`);
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
}

function setPaperError(message) {
  const element = document.querySelector("#paper-error");
  element.textContent = message;
  element.classList.toggle("hidden", !message);
}

function setConferenceError(message) {
  const element = document.querySelector("#conference-error");
  element.textContent = message;
  element.classList.toggle("hidden", !message);
}

function selectVenue(venue) {
  document.querySelectorAll("[data-venue]").forEach((button) => {
    const selected = button.dataset.venue === venue;
    button.classList.toggle("selected", selected);
    button.setAttribute("aria-pressed", String(selected));
    button.textContent = button.dataset.venue === "IEEE" && selected ? `✓ ${button.dataset.venue}` : button.dataset.venue;
  });
  document.querySelector("#venue-input").value = venue;
}

async function refreshState() {
  const next = await request("/api/state");
  Object.assign(state, next);
  renderState();
}

document.addEventListener("click", async (event) => {
  const target = event.target instanceof Element ? event.target : null;
  if (!target) return;
  const openConference = target.closest("[data-open-conference]");
  const openAi = target.closest("[data-open-ai]");
  const openEnterprise = target.closest("[data-open-enterprise]");
  const closeEnterprise = target.closest("[data-close-enterprise]");
  const logout = target.closest("[data-logout]");
  const topUp = target.closest("[data-top-up]");
  const venue = target.closest("[data-venue]");
  if (openConference) {
    setConferenceError("");
    openDialog("conference-dialog");
  } else if (openAi) {
    openDialog("ai-dialog");
  } else if (openEnterprise) {
    openDialog("enterprise-dialog");
  } else if (closeEnterprise) {
    closeDialog("enterprise-dialog");
  } else if (logout) {
    try {
      const result = await request("/api/logout", { method: "POST" });
      Object.assign(state, result.state);
      renderState();
      showToast("You have been logged out.");
    } catch (error) {
      showToast(error.message);
    }
  } else if (venue) {
    selectVenue(venue.dataset.venue);
  } else if (topUp) {
    try {
      const result = await request("/api/credits/top-up", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ amount: Number(topUp.dataset.topUp) }),
      });
      Object.assign(state, result.state);
      renderState();
      showToast(`${topUp.dataset.topUp} demo credits added. No payment was taken.`);
    } catch (error) {
      showToast(error.message);
    }
  }
});

document.querySelector("#conference-search").addEventListener("input", renderConferences);
window.addEventListener("hashchange", navigate);

document.querySelector("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = document.querySelector("#login-submit");
  const errorElement = document.querySelector("#login-error");
  errorElement.classList.add("hidden");
  errorElement.textContent = "";
  button.disabled = true;
  button.textContent = "Signing in…";
  try {
    const values = Object.fromEntries(new FormData(form));
    const result = await request("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
    Object.assign(state, result.state);
    renderState();
    form.reset();
  } catch (error) {
    errorElement.textContent = error.message;
    errorElement.classList.remove("hidden");
  } finally {
    button.disabled = false;
    button.innerHTML = 'Continue <span aria-hidden="true">→</span>';
  }
});

document.querySelector("#paper-file").addEventListener("change", (event) => {
  const file = event.target.files[0];
  const label = document.querySelector("#selected-file");
  label.textContent = file ? `${file.name} · ${(file.size / (1024 * 1024)).toFixed(2)} MB` : "";
  label.classList.toggle("hidden", !file);
  setPaperError("");
});

const uploadZone = document.querySelector(".upload-zone");
["dragenter", "dragover"].forEach((eventName) => uploadZone.addEventListener(eventName, (event) => {
  event.preventDefault();
  uploadZone.classList.add("drag-over");
}));
["dragleave", "drop"].forEach((eventName) => uploadZone.addEventListener(eventName, (event) => {
  event.preventDefault();
  uploadZone.classList.remove("drag-over");
}));
uploadZone.addEventListener("drop", (event) => {
  const [file] = event.dataTransfer.files;
  if (!file) return;
  const input = document.querySelector("#paper-file");
  const transfer = new DataTransfer();
  transfer.items.add(file);
  input.files = transfer.files;
  input.dispatchEvent(new Event("change", { bubbles: true }));
});

document.querySelector("#conference-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  setConferenceError("");
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    const values = Object.fromEntries(new FormData(form));
    const result = await request("/api/conferences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
    Object.assign(state, result.state);
    renderState();
    form.reset();
    closeDialog("conference-dialog");
    showToast("Your conference has been added.");
    window.location.hash = "conferences";
  } catch (error) {
    setConferenceError(error.message);
  } finally {
    button.disabled = false;
  }
});

document.querySelector("#paper-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  setPaperError("");
  const form = event.currentTarget;
  const fileInput = document.querySelector("#paper-file");
  const button = document.querySelector("#check-submit");
  const file = fileInput.files[0];
  if (!file) {
    setPaperError("Choose a PDF, DOCX, or ZIP file before running checks.");
    fileInput.focus();
    return;
  }
  if (file.size > 20 * 1024 * 1024) {
    setPaperError("Files must be 20 MB or smaller.");
    return;
  }
  button.disabled = true;
  button.textContent = "Checking…";
  try {
    const result = await request("/api/papers/check", { method: "POST", body: new FormData(form) });
    Object.assign(state, result.state);
    renderState();
    form.reset();
    selectVenue("IEEE");
    document.querySelector("#selected-file").classList.add("hidden");
    showToast("Your file check is ready. One paper credit was used.");
  } catch (error) {
    setPaperError(error.message);
  } finally {
    button.disabled = false;
    button.innerHTML = 'Run checks <span aria-hidden="true">→</span>';
  }
});

document.querySelector("#ai-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const answer = document.querySelector("#ai-answer");
  button.disabled = true;
  button.textContent = "Thinking…";
  answer.classList.add("hidden");
  try {
    const result = await request("/api/ai", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: document.querySelector("#ai-question").value }),
    });
    answer.textContent = result.answer;
    answer.classList.remove("hidden");
  } catch (error) {
    answer.textContent = error.message;
    answer.classList.remove("hidden");
  } finally {
    button.disabled = false;
    button.innerHTML = 'Get a tip <span aria-hidden="true">→</span>';
  }
});

document.addEventListener("DOMContentLoaded", () => {
  navigate();
  refreshState().catch((error) => {
    showToast(`Could not load your workspace: ${error.message}`);
    document.querySelectorAll(".button").forEach((button) => { button.disabled = true; });
  });
});
