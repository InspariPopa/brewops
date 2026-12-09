// BrewOps frontend — vanilla JS, no dependencies, no build step.

async function fetchJSON(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `${response.status} ${response.statusText}`);
  }
  return response.json();
}

// ---- dashboard ----

function renderDrinkBars(perDrink) {
  const container = document.getElementById("drink-bars");
  container.innerHTML = "";
  const max = Math.max(1, ...perDrink.map((d) => d.count));
  for (const drink of perDrink) {
    const row = document.createElement("div");
    row.className = "bar-row";
    row.innerHTML = `
      <span class="bar-label">${drink.label}</span>
      <span class="bar-track"><span class="bar-fill" style="width:${(drink.count / max) * 100}%"></span></span>
      <span class="bar-count">${drink.count}</span>`;
    container.appendChild(row);
  }
}

const MAX_FILL_DAYS = 366;
const MAX_GAP_DAYS = 14;
const GAP_SLOTS = 3;

// Replace each run of more than MAX_GAP_DAYS empty days between two active days with a
// single gap slot, so a long quiet stretch can't squeeze the real data into a corner.
function collapseGaps(days) {
  const items = [];
  let i = 0;
  while (i < days.length) {
    if (days[i].count === 0) {
      let j = i;
      while (j < days.length && days[j].count === 0) j++;
      const interior = i > 0 && j < days.length;
      if (interior && j - i > MAX_GAP_DAYS) {
        items.push({ gap: true, from: days[i].day, to: days[j - 1].day, days: j - i });
        i = j;
        continue;
      }
    }
    items.push(days[i]);
    i++;
  }
  return items;
}

// Every calendar day from `first` to `last` (YYYY-MM-DD, inclusive), using the
// server's count or 0. UTC arithmetic keeps DST from skipping or repeating days.
function fillDays(perDay, first, last) {
  const counts = new Map(perDay.map((d) => [d.day, d.count]));
  const parse = (s) => {
    const [y, m, d] = s.split("-").map(Number);
    return Date.UTC(y, m - 1, d);
  };
  const dayMs = 24 * 60 * 60 * 1000;
  const days = [];
  for (let t = parse(first); t <= parse(last); t += dayMs) {
    const key = new Date(t).toISOString().slice(0, 10);
    days.push({ day: key, count: counts.get(key) || 0 });
  }
  return days;
}

function renderTimeline(perDay, range) {
  const svg = document.getElementById("timeline");
  svg.innerHTML = "";
  if (perDay.length === 0) return;
  // Show days with no brews as zero-height bars so bars sit at their real calendar position.
  const first = (range && range.start) || perDay[0].day;
  const last = (range && range.end) || perDay[perDay.length - 1].day;
  const spanDays = (Date.parse(last) - Date.parse(first)) / 86400000 + 1;
  if (spanDays >= 1 && spanDays <= MAX_FILL_DAYS) {
    perDay = fillDays(perDay, first, last);
  }
  const width = 600;
  const height = 130;
  const max = Math.max(1, ...perDay.map((d) => d.count));
  const items = collapseGaps(perDay);
  const slots = items.reduce((n, d) => n + (d.gap ? GAP_SLOTS : 1), 0);
  const barWidth = width / slots;
  let x = 0;
  items.forEach((day) => {
    const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
    if (day.gap) {
      rect.setAttribute("x", x + barWidth * (GAP_SLOTS / 2) - 0.5);
      rect.setAttribute("y", 0);
      rect.setAttribute("width", 1);
      rect.setAttribute("height", height);
      rect.setAttribute("class", "timeline-gap");
      title.textContent = `${day.from} to ${day.to}: no brews (${day.days} days)`;
      x += barWidth * GAP_SLOTS;
    } else {
      const barHeight = (day.count / max) * (height - 10);
      rect.setAttribute("x", x);
      rect.setAttribute("y", height - barHeight);
      rect.setAttribute("width", Math.max(0.5, barWidth - 0.6));
      rect.setAttribute("height", barHeight);
      rect.setAttribute("class", "timeline-bar");
      title.textContent = `${day.day}: ${day.count} brews`;
      x += barWidth;
    }
    rect.appendChild(title);
    svg.appendChild(rect);
  });
}

function renderMachineCards(healths, filtered) {
  const container = document.getElementById("machine-cards");
  container.innerHTML = "";
  for (const m of healths) {
    const card = document.createElement("div");
    card.className = "card";
    const maintenance = m.last_maintenance
      ? `${m.last_maintenance.type} on ${m.last_maintenance.timestamp.slice(0, 10)}`
      : "none on record";
    const specialty = m.specialty
      ? `${m.specialty} ${Math.round((m.specialty_count / m.brew_count) * 100)}% (${m.specialty_count})`
      : filtered
        ? "No brews in range"
        : "No brews yet";
    const sinceMaintenance =
      m.brews_since_maintenance === null ? "" : ` · ${m.brews_since_maintenance} since last maintenance`;
    const errors = m.recent_errors.length
      ? `<p class="errors">Recent errors: ${m.recent_errors
          .map((e) => `${e.error_code || "?"} (${e.timestamp.slice(0, 10)})`)
          .join(", ")}</p>`
      : "";
    card.innerHTML = `
      <h3>${m.name}</h3>
      <p class="badge">${m.has_telemetry ? "telemetry" : "manual log"}</p>
      <p>Specialty: ${specialty}</p>
      <p>${m.brew_count} ${filtered ? "brews in range" : "total brews"}${sinceMaintenance}</p>
      <p>Last brew: ${m.last_brew ? m.last_brew.slice(0, 16) : "never"}</p>
      <p>Last maintenance: ${maintenance}</p>
      ${errors}`;
    container.appendChild(card);
  }
}

// ---- date-range filter ----
// The two date inputs are the single source of truth for the current range.

function getRange() {
  return {
    start: document.getElementById("filter-start").value || null,
    end: document.getElementById("filter-end").value || null,
  };
}

function rangeQuery(range) {
  const params = new URLSearchParams();
  if (range.start) params.set("start", range.start);
  if (range.end) params.set("end", range.end);
  const query = params.toString();
  return query ? `?${query}` : "";
}

// YYYY-MM-DD in local time (toISOString alone would give the UTC date).
function localDateString(date) {
  const local = new Date(date);
  local.setMinutes(local.getMinutes() - local.getTimezoneOffset());
  return local.toISOString().slice(0, 10);
}

let dashboardRequestId = 0;

async function loadDashboard() {
  const requestId = ++dashboardRequestId;
  const range = getRange();
  const query = rangeQuery(range);
  const filtered = query !== "";

  const stats = await fetchJSON(`/api/stats${query}`);
  const machines = await fetchJSON("/api/machines");
  const healths = await Promise.all(
    machines.map((m) => fetchJSON(`/api/machines/${m.id}${query}`))
  );
  // A newer load started while we were waiting: let it render instead.
  if (requestId !== dashboardRequestId) return;

  document.getElementById("total-brews").textContent = stats.total_brews;
  document.getElementById("total-brews-label").textContent = filtered
    ? "brews in range"
    : "brews total";
  const lastDay = stats.per_day[stats.per_day.length - 1];
  document.getElementById("brews-today").textContent = lastDay ? lastDay.count : 0;
  renderDrinkBars(stats.per_drink);
  renderTimeline(stats.per_day, range);
  document.getElementById("timeline-empty").hidden = stats.total_brews !== 0;

  document.getElementById("machine-count").textContent = machines.length;
  renderMachineCards(healths, filtered);
}

function showFilterMessage(text) {
  const message = document.getElementById("filter-message");
  message.textContent = text;
  message.className = text ? "message error" : "message";
}

function applyFilter() {
  showFilterMessage("");
  const { start, end } = getRange();
  if (start && end && start > end) {
    showFilterMessage("“From” is after “To”.");
    return; // keep the previous numbers on screen
  }
  loadDashboard().catch((error) => showFilterMessage(error.message));
}

function setupFilter() {
  const startInput = document.getElementById("filter-start");
  const endInput = document.getElementById("filter-end");
  startInput.addEventListener("change", applyFilter);
  endInput.addEventListener("change", applyFilter);
  for (const button of document.querySelectorAll("[data-preset]")) {
    button.addEventListener("click", () => {
      const preset = button.dataset.preset;
      if (preset === "all") {
        startInput.value = "";
        endInput.value = "";
      } else {
        const days = Number(preset);
        const first = new Date();
        first.setDate(first.getDate() - (days - 1));
        startInput.value = localDateString(first);
        endInput.value = localDateString(new Date());
      }
      applyFilter();
    });
  }
}

// ---- forms ----

function localNow() {
  const now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 16); // datetime-local format
}

function fillSelect(select, items, valueKey, labelKey) {
  select.innerHTML = "";
  for (const item of items) {
    const option = document.createElement("option");
    option.value = item[valueKey];
    option.textContent = item[labelKey];
    select.appendChild(option);
  }
}

async function setupForms() {
  const machines = await fetchJSON("/api/machines");
  const drinks = await fetchJSON("/api/drink-types");
  fillSelect(document.getElementById("brew-machine"), machines, "id", "name");
  fillSelect(document.getElementById("brew-drink"), drinks, "name", "label");
  fillSelect(document.getElementById("maintenance-machine"), machines, "id", "name");
  document.getElementById("brew-timestamp").value = localNow();
  document.getElementById("maintenance-timestamp").value = localNow();

  document.getElementById("brew-form").addEventListener("submit", (event) =>
    submitForm(event, "/api/brews", "brew-message", () => ({
      machine_id: Number(document.getElementById("brew-machine").value),
      drink_type: document.getElementById("brew-drink").value,
      timestamp: document.getElementById("brew-timestamp").value,
    }))
  );

  document.getElementById("maintenance-form").addEventListener("submit", (event) =>
    submitForm(event, "/api/maintenance", "maintenance-message", () => ({
      machine_id: Number(document.getElementById("maintenance-machine").value),
      type: document.getElementById("maintenance-type").value,
      timestamp: document.getElementById("maintenance-timestamp").value,
      note: document.getElementById("maintenance-note").value || null,
    }))
  );
}

async function submitForm(event, url, messageId, buildPayload) {
  event.preventDefault();
  const message = document.getElementById(messageId);
  message.textContent = "";
  message.className = "message";
  try {
    await fetchJSON(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildPayload()),
    });
    message.textContent = "Logged.";
    message.classList.add("ok");
    await loadDashboard();
  } catch (error) {
    message.textContent = error.message;
    message.classList.add("error");
  }
}

setupFilter();
loadDashboard().catch((error) => {
  document.getElementById("total-brews").textContent = "!";
  console.error("Dashboard failed to load:", error);
});
setupForms().catch((error) => console.error("Form setup failed:", error));
