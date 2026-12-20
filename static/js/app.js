/**
 * app.js
 * ------
 * Frontend controller for Smart Helmet - Helmet and Strap Detection System.
 *
 * Connects all buttons and indicators directly to the Python Flask backend API
 * so every page reflects real, persistent SQLite simulation state.
 */

(function () {
  "use strict";

  const SOUND_KEY = "smart_helmet_sound_enabled";
  let currentFilter = "all";
  let searchTimer = null;
  let deferredInstallPrompt = null;
  let lastKnownState = null;
  let speedSliderTimer = null;

  // ---------------------------------------------------------------------------
  // Utility: Web Audio confirmation / warning tones (no external audio files)
  // ---------------------------------------------------------------------------
  function isSoundEnabled() {
    const saved = localStorage.getItem(SOUND_KEY);
    return saved === null ? true : saved === "true";
  }

  function setSoundEnabled(enabled) {
    localStorage.setItem(SOUND_KEY, String(Boolean(enabled)));
    updateSoundButtonUI();
  }

  function updateSoundButtonUI() {
    const btn = document.getElementById("soundToggleBtn");
    if (!btn) return;
    const enabled = isSoundEnabled();
    btn.classList.toggle("muted", !enabled);
    btn.title = enabled ? "Mute simulation alerts" : "Unmute simulation alerts";
    const icon = btn.querySelector("i");
    if (icon) {
      icon.className = enabled ? "bi bi-volume-up-fill" : "bi bi-volume-mute-fill";
    }
  }

  function playTone(type) {
    if (!isSoundEnabled()) return;
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();

      const beep = (freq, startOffset, duration, gainVal = 0.08) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = type === "denied" ? "sawtooth" : "sine";
        osc.frequency.setValueAtTime(freq, ctx.currentTime + startOffset);
        gain.gain.setValueAtTime(gainVal, ctx.currentTime + startOffset);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + startOffset + duration);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(ctx.currentTime + startOffset);
        osc.stop(ctx.currentTime + startOffset + duration);
      };

      if (type === "granted") {
        beep(523.25, 0, 0.12, 0.07);
        beep(659.25, 0.12, 0.12, 0.07);
        beep(783.99, 0.24, 0.22, 0.08);
      } else if (type === "denied") {
        beep(240, 0, 0.14, 0.07);
        beep(190, 0.17, 0.2, 0.08);
      } else {
        beep(440, 0, 0.08, 0.04);
      }
    } catch (_err) {
      // Ignore audio errors if browser blocks autoplay before interaction
    }
  }

  // ---------------------------------------------------------------------------
  // Utility: Toast Notification Banner
  // ---------------------------------------------------------------------------
  function showToast(message, variant = "info") {
    let container = document.getElementById("toastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "toastContainer";
      container.className = "toast-container-auto";
      document.body.appendChild(container);
    }

    const iconMap = {
      success: "bi-check-circle-fill text-success",
      error: "bi-exclamation-triangle-fill text-danger",
      info: "bi-info-circle-fill text-info",
    };

    const toast = document.createElement("div");
    toast.className = `toast-auto ${variant}`;
    toast.innerHTML = `<i class="bi ${iconMap[variant] || iconMap.info}"></i><span></span>`;
    toast.querySelector("span").textContent = message;
    container.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateY(10px)";
      toast.style.transition = "all 0.25s ease";
      setTimeout(() => toast.remove(), 260);
    }, 3200);
  }

  // ---------------------------------------------------------------------------
  // Utility: Escape HTML to safely render history text
  // ---------------------------------------------------------------------------
  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = String(text ?? "");
    return div.innerHTML;
  }

  // ---------------------------------------------------------------------------
  // Utility: JSON fetch wrapper with clear error handling
  // ---------------------------------------------------------------------------
  async function apiRequest(url, options = {}) {
    const config = {
      headers: { "Content-Type": "application/json" },
      ...options,
    };
    const response = await fetch(url, config);
    const data = await response.json().catch(() => ({
      success: false,
      error: `Unexpected server response (${response.status})`,
    }));

    if (!response.ok || !data.success) {
      throw new Error(data.error || `Request failed with status ${response.status}`);
    }
    return data;
  }

  // ---------------------------------------------------------------------------
  // Live Clock in Topbar
  // ---------------------------------------------------------------------------
  function startClock() {
    const el = document.getElementById("topbarClock");
    if (!el) return;
    const update = () => {
      const now = new Date();
      el.textContent = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    };
    update();
    setInterval(update, 1000);
  }

  // ---------------------------------------------------------------------------
  // UI Synchronizer: Updates every live element across all 6 pages
  // ---------------------------------------------------------------------------
  function syncUI(state) {
    if (!state) return;
    lastKnownState = state;

    const helmetOn = Boolean(state.helmet_detected);
    const granted = Boolean(state.permission_granted);
    const engineRunning = Boolean(state.engine_running);
    const speedKmh = Number(state.speed_kmh ?? 0);
    const maxSpeedKmh = Number(state.max_speed_kmh ?? 0);
    const speedLimitKmh = Number(state.speed_limit_kmh ?? 80);
    const cautionStart = Math.max(10, Math.round(speedLimitKmh * 0.8));
    const rpm = Number(state.rpm ?? 0);
    const gear = state.gear ?? "N";
    const speedZone = String(state.speed_zone ?? "OFF").toLowerCase();
    const speedZoneLabel = state.speed_zone_label ?? "ENGINE STANDBY";
    const isOverspeed = Boolean(state.is_overspeed);
    const stats = state.stats || {};

    // 1. Topbar permission pill
    const pill = document.getElementById("topbarPermissionPill");
    if (pill) {
      pill.classList.toggle("granted", granted);
      pill.classList.toggle("denied", !granted);
      const dot = pill.querySelector(".pulse-dot");
      if (dot) {
        dot.classList.toggle("green", granted);
        dot.classList.toggle("red", !granted);
      }
      const txt = pill.querySelector(".pill-text");
      if (txt) {
        txt.textContent = granted ? "PERMISSION GRANTED" : "PERMISSION DENIED";
      }
    }

    // 2. Helmet status readouts & badges
    document.querySelectorAll("[data-bind='helmet-status']").forEach((el) => {
      el.textContent = state.helmet_status;
      el.classList.toggle("is-on", helmetOn);
      el.classList.toggle("is-off", !helmetOn);
    });

    document.querySelectorAll("[data-bind='helmet-card']").forEach((el) => {
      el.classList.toggle("state-granted", helmetOn);
      el.classList.toggle("state-denied", !helmetOn);
    });

    document.querySelectorAll("[data-bind='helmet-stage']").forEach((el) => {
      el.classList.toggle("active-green", helmetOn);
      el.classList.toggle("active-red", !helmetOn);
    });

    document.querySelectorAll("[data-bind='helmet-signal']").forEach((el) => {
      el.textContent = helmetOn ? "HIGH (1) • IR LOCKED" : "LOW (0) • NO TARGET";
    });

    document.querySelectorAll("[data-bind='helmet-pressure']").forEach((el) => {
      el.textContent = helmetOn ? "2.4 N (Seated)" : "0.0 N (Unseated)";
    });

    document.querySelectorAll("[data-bind='helmet-svg-visor']").forEach((el) => {
      el.setAttribute("fill", helmetOn ? "#22c55e" : "#ef4444");
      el.setAttribute("opacity", helmetOn ? "0.88" : "0.42");
    });

    document.querySelectorAll("[data-bind='helmet-svg-wave']").forEach((el) => {
      el.setAttribute("stroke", helmetOn ? "#4ade80" : "#64748b");
      el.setAttribute("opacity", helmetOn ? "0.95" : "0.25");
    });

    // 4. Overall permission readouts & cards
    document.querySelectorAll("[data-bind='permission-status']").forEach((el) => {
      el.textContent = state.permission_status;
      el.classList.toggle("is-on", granted);
      el.classList.toggle("is-off", !granted);
      el.classList.toggle("is-granted", granted);
      el.classList.toggle("is-denied", !granted);
    });

    document.querySelectorAll("[data-bind='permission-card']").forEach((el) => {
      el.classList.toggle("state-granted", granted);
      el.classList.toggle("state-denied", !granted);
    });

    document.querySelectorAll("[data-bind='permission-reason']").forEach((el) => {
      el.textContent = state.reason || "";
    });

    // 5. KPI stats
    document.querySelectorAll("[data-bind='stat-total']").forEach((el) => {
      el.textContent = stats.total_tests ?? 0;
    });
    document.querySelectorAll("[data-bind='stat-granted']").forEach((el) => {
      el.textContent = stats.granted_count ?? 0;
    });
    document.querySelectorAll("[data-bind='stat-denied']").forEach((el) => {
      el.textContent = stats.denied_count ?? 0;
    });
    document.querySelectorAll("[data-bind='stat-rate']").forEach((el) => {
      el.textContent = `${stats.approval_rate ?? 0}%`;
    });

    // 6. Active button highlighting
    document.querySelectorAll("[data-action='helmet-on']").forEach((btn) => {
      btn.classList.toggle("active-choice", helmetOn);
    });
    document.querySelectorAll("[data-action='helmet-off']").forEach((btn) => {
      btn.classList.toggle("active-choice", !helmetOn);
    });

    // 7. Truth table active row highlighting
    document.querySelectorAll("[data-truth-row]").forEach((row) => {
      const rHelmet = row.getAttribute("data-helmet") === "true";
      const isActive = rHelmet === helmetOn;
      row.classList.toggle("active-truth-row", isActive);
      row.classList.toggle("granted-row", isActive && granted);
    });

    // 8. Safety Interlock SVG wires
    const wireHelmet = document.getElementById("wireHelmet");
    const wireOut = document.getElementById("wireOutput");
    const gateBody = document.getElementById("andGateBody");
    const gateOutLabel = document.getElementById("andGateOutLabel");
    if (wireHelmet) wireHelmet.setAttribute("stroke", helmetOn ? "#22c55e" : "#ef4444");
    if (wireOut) wireOut.setAttribute("stroke", granted ? "#22c55e" : "#ef4444");
    if (gateBody) gateBody.setAttribute("stroke", granted ? "#22c55e" : "#38bdf8");
    if (gateOutLabel) {
      gateOutLabel.textContent = granted ? "1 (ALLOW)" : "0 (LOCK)";
      gateOutLabel.setAttribute("fill", granted ? "#4ade80" : "#f87171");
    }

    // 9. Virtual Bike Instrument Cluster (Simulation & Home Pages)
    const cluster = document.getElementById("bikeCluster");
    const speedNeedle = document.getElementById("speedNeedle");
    const rpmText = document.getElementById("clusterRpm");
    const speedText = document.getElementById("clusterSpeed");
    const engineBadge = document.getElementById("clusterEngineState");
    const stopBtn = document.getElementById("stopEngineBtn");
    const speedSlider = document.getElementById("speedSlider");
    const roadLines = document.getElementById("speedRoadLines");
    const zoneBadge = document.getElementById("speedZoneBadge");
    const checkPanel = document.getElementById("speedCheckPanel");
    const checkMsg = document.getElementById("speedCheckMessage");

    if (cluster) {
      cluster.classList.toggle("running", engineRunning && !isOverspeed);
      cluster.classList.toggle("overspeed", isOverspeed);
    }
    if (speedNeedle) {
      // -120deg = 0 km/h, +120deg = 120 km/h (2deg per km/h)
      const angle = -120 + Math.max(0, Math.min(120, speedKmh)) * 2;
      speedNeedle.style.transform = `rotate(${angle}deg)`;
    }
    if (rpmText) {
      rpmText.textContent = `${rpm.toLocaleString()} RPM`;
    }
    if (speedText) {
      speedText.textContent = String(speedKmh);
      speedText.setAttribute(
        "fill",
        isOverspeed ? "#f87171" : engineRunning ? "#4ade80" : "#f8fafc"
      );
    }
    if (engineBadge) {
      engineBadge.textContent = engineRunning ? "BIKE ON • RUNNING" : "BIKE OFF • STANDBY";
      engineBadge.classList.toggle("is-on", engineRunning);
      engineBadge.classList.toggle("is-off", !engineRunning);
    }
    if (stopBtn) {
      stopBtn.disabled = !engineRunning;
      stopBtn.classList.toggle("disabled", !engineRunning);
      stopBtn.classList.toggle("opacity-50", !engineRunning);
    }

    // Sync slider and speed buttons
    if (speedSlider) {
      speedSlider.disabled = !engineRunning;
      if (document.activeElement !== speedSlider) {
        speedSlider.value = String(speedKmh);
      }
    }
    document.querySelectorAll(".speed-ctrl-btn").forEach((btn) => {
      btn.disabled = !engineRunning;
    });

    // Animated road lines speed inversely proportional to km/h
    if (roadLines) {
      roadLines.classList.toggle("moving", engineRunning && speedKmh > 0);
      roadLines.classList.toggle("overspeed", isOverspeed);
      if (speedKmh > 0) {
        const dur = Math.max(0.14, 1.8 - (speedKmh / 120) * 1.62).toFixed(2);
        roadLines.style.setProperty("--road-duration", `${dur}s`);
      }
    }

    if (zoneBadge) {
      zoneBadge.className = `speed-zone-badge zone-${speedZone}`;
    }

    document.querySelectorAll("[data-bind='speed-zone-label']").forEach((el) => {
      el.textContent = speedZoneLabel;
    });
    document.querySelectorAll("[data-bind='cluster-gear']").forEach((el) => {
      el.textContent = gear;
    });
    document.querySelectorAll("[data-bind='max-speed']").forEach((el) => {
      el.textContent = String(maxSpeedKmh);
    });
    document.querySelectorAll("[data-bind='speed-limit']").forEach((el) => {
      el.textContent = String(speedLimitKmh);
    });
    document.querySelectorAll("[data-bind='limit-caution']").forEach((el) => {
      el.textContent = String(Math.max(0, cautionStart - 1));
    });
    document.querySelectorAll("[data-bind='limit-caution-start']").forEach((el) => {
      el.textContent = String(cautionStart);
    });
    const limitInput = document.getElementById("speedLimitInput");
    if (limitInput && document.activeElement !== limitInput) {
      limitInput.value = String(speedLimitKmh);
    }
    document.querySelectorAll("[data-bind='home-speed']").forEach((el) => {
      el.textContent = String(speedKmh);
    });
    document.querySelectorAll("[data-bind='home-engine-badge']").forEach((el) => {
      el.textContent = engineRunning ? "BIKE ON" : "BIKE OFF";
      el.classList.toggle("is-on", engineRunning);
      el.classList.toggle("is-off", !engineRunning);
    });
    document.querySelectorAll("[data-bind='home-bike-card']").forEach((el) => {
      el.classList.toggle("state-granted", engineRunning && !isOverspeed);
      el.classList.toggle("state-denied", isOverspeed);
    });

    if (checkPanel) {
      checkPanel.classList.toggle("warn", isOverspeed);
    }
    if (checkMsg) {
      if (engineRunning) {
        checkMsg.innerHTML =
          `Bike is ON at <strong class="text-white">${speedKmh} km/h</strong> ` +
          `(Gear <strong class="text-white">${escapeHtml(gear)}</strong>, ${rpm.toLocaleString()} RPM) &mdash; ` +
          `<strong class="${isOverspeed ? "text-danger" : "text-success"}">${escapeHtml(speedZoneLabel)}</strong>. ` +
          `Session Top Speed: <strong class="text-info">${maxSpeedKmh} km/h</strong>.`;
      } else {
        checkMsg.innerHTML =
          `Bike is currently OFF (0 km/h). Turn Helmet ON, then press ` +
          `<strong class="text-white">BIKE START</strong> to test speed!`;
      }
    }

    // Telltale icons inside cluster
    const ttHelmet = document.getElementById("ttHelmet");
    const ttEngine = document.getElementById("ttEngine");
    const ttLock = document.getElementById("ttLock");
    if (ttHelmet) {
      ttHelmet.classList.toggle("on-green", helmetOn);
      ttHelmet.classList.toggle("on-red", !helmetOn);
    }
    if (ttEngine) {
      ttEngine.classList.toggle("on-green", engineRunning);
      ttEngine.classList.toggle("on-blue", granted && !engineRunning);
      ttEngine.classList.toggle("on-red", !granted);
    }
    if (ttLock) {
      ttLock.classList.toggle("on-green", granted);
      ttLock.classList.toggle("on-red", !granted);
    }

    // Updated timestamp
    document.querySelectorAll("[data-bind='updated-at']").forEach((el) => {
      el.textContent = state.updated_at || "";
    });

    // 10. IR Auto-Start Mode buttons & labels
    const autoStartOn = state.auto_start_enabled !== false;
    document.querySelectorAll("[data-bind='auto-start-btn']").forEach((btn) => {
      btn.classList.toggle("btn-auto-green", autoStartOn);
      btn.classList.toggle("btn-auto-outline", !autoStartOn);
    });
    document.querySelectorAll("[data-bind='auto-start-label']").forEach((el) => {
      const isShort = el.textContent.trim().startsWith("Auto-Start");
      el.textContent = isShort
        ? `Auto-Start: ${autoStartOn ? "ON" : "OFF"}`
        : `IR Auto-Start: ${autoStartOn ? "ON" : "OFF"}`;
    });
  }

  // ---------------------------------------------------------------------------
  // Refresh recent logs (Home / Simulation pages) & full table (History page)
  // ---------------------------------------------------------------------------
  function buildHistoryRowHtml(row, includeDelete = false) {
    const isGranted = Boolean(row.is_granted);
    const helmetBadge = row.helmet_status === "DETECTED"
      ? '<span class="status-badge is-on py-1 px-2" style="font-size:0.7rem;">DETECTED</span>'
      : '<span class="status-badge is-off py-1 px-2" style="font-size:0.7rem;">NOT DETECTED</span>';
    const resultBadge = isGranted
      ? '<span class="status-badge is-granted py-1 px-2" style="font-size:0.7rem;"><i class="bi bi-check-circle-fill"></i> GRANTED</span>'
      : '<span class="status-badge is-denied py-1 px-2" style="font-size:0.7rem;"><i class="bi bi-x-circle-fill"></i> DENIED</span>';

    const deleteCell = includeDelete
      ? `<td class="text-end">
           <button type="button" class="btn btn-sm btn-auto btn-auto-outline py-1 px-2"
                   data-delete-id="${row.id}" title="Delete record #${row.id}">
             <i class="bi bi-trash3"></i>
           </button>
         </td>`
      : "";

    return `
      <tr>
        <td class="font-mono-tech text-secondary-soft">#${row.id}</td>
        <td class="font-mono-tech text-nowrap">${escapeHtml(row.timestamp)}</td>
        <td>${helmetBadge}</td>
        <td>${resultBadge}</td>
        <td class="text-secondary-soft small">${escapeHtml(row.reason)}</td>
        ${deleteCell}
      </tr>
    `;
  }

  async function refreshRecentHistory() {
    const tbody = document.getElementById("recentHistoryBody");
    if (!tbody) return;
    const limit = tbody.getAttribute("data-limit") || "5";
    try {
      const data = await apiRequest(`/api/history?limit=${limit}`);
      if (!data.history.length) {
        tbody.innerHTML = `
          <tr>
            <td colspan="5" class="text-center text-muted-soft py-4">
              <i class="bi bi-clock-history me-1"></i>
              No simulation attempts recorded yet. Press <strong>Bike Start</strong> to log your first test.
            </td>
          </tr>`;
        return;
      }
      tbody.innerHTML = data.history.map((r) => buildHistoryRowHtml(r, false)).join("");
    } catch (_err) {
      // Keep existing rows silently on transient poll errors
    }
  }

  async function refreshFullHistory() {
    const tbody = document.getElementById("fullHistoryBody");
    if (!tbody) return;
    const searchInput = document.getElementById("historySearchInput");
    const q = searchInput ? searchInput.value.trim() : "";
    const countLabel = document.getElementById("historyCountLabel");

    try {
      const params = new URLSearchParams({ status: currentFilter, q });
      const data = await apiRequest(`/api/history?${params.toString()}`);

      if (countLabel) {
        countLabel.textContent = `${data.count} record${data.count === 1 ? "" : "s"}`;
      }

      if (data.stats) {
        document.querySelectorAll("[data-bind='stat-total']").forEach((el) => el.textContent = data.stats.total_tests);
        document.querySelectorAll("[data-bind='stat-granted']").forEach((el) => el.textContent = data.stats.granted_count);
        document.querySelectorAll("[data-bind='stat-denied']").forEach((el) => el.textContent = data.stats.denied_count);
        document.querySelectorAll("[data-bind='stat-rate']").forEach((el) => el.textContent = `${data.stats.approval_rate}%`);
      }

      if (!data.history.length) {
        tbody.innerHTML = `
          <tr>
            <td colspan="6" class="text-center text-muted-soft py-5">
              <i class="bi bi-inbox fs-2 d-block mb-2 opacity-50"></i>
              No matching simulation records found.
            </td>
          </tr>`;
        return;
      }
      tbody.innerHTML = data.history.map((r) => buildHistoryRowHtml(r, true)).join("");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // ---------------------------------------------------------------------------
  // Action Handlers
  // ---------------------------------------------------------------------------
  async function setHelmet(detected) {
    try {
      const data = await apiRequest("/api/helmet", {
        method: "POST",
        body: JSON.stringify({ detected, source: "dashboard" }),
      });
      syncUI(data.state);

      const banner = document.getElementById("startResultBanner");
      const bannerTitle = document.getElementById("startResultTitle");
      const bannerReason = document.getElementById("startResultReason");
      if (banner && bannerTitle && bannerReason) {
        if (data.auto_started) {
          banner.classList.remove("denied");
          banner.classList.add("granted");
          bannerTitle.innerHTML = '<i class="bi bi-check-circle-fill me-2"></i>HELMET DETECTED — BIKE AUTO-STARTED!';
          bannerReason.textContent = "IR Auto-Start active: Speed controls unlocked.";
        } else if (data.auto_stopped) {
          banner.classList.remove("granted");
          banner.classList.add("denied");
          bannerTitle.innerHTML = '<i class="bi bi-shield-x me-2"></i>HELMET REMOVED — BIKE AUTO-STOPPED';
          bannerReason.textContent = "Safety interlock stopped the bike and reset speed to 0 km/h.";
        }
      }

      if (data.auto_started) {
        playTone("granted");
        showToast(data.message, "success");
        await refreshRecentHistory();
        await refreshFullHistory();
      } else if (data.auto_stopped) {
        playTone("denied");
        showToast(data.message, "error");
        await refreshRecentHistory();
        await refreshFullHistory();
      } else {
        playTone("click");
        showToast(data.message, detected ? "success" : "info");
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function toggleAutoStart() {
    const nextVal = !(lastKnownState && lastKnownState.auto_start_enabled !== false);
    try {
      const data = await apiRequest("/api/auto-start", {
        method: "POST",
        body: JSON.stringify({ enabled: nextVal }),
      });
      syncUI(data.state);
      playTone("click");
      showToast(data.message, nextVal ? "success" : "info");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function triggerStartRequest() {
    const startBtn = document.querySelector("[data-action='start-request']");
    const banner = document.getElementById("startResultBanner");
    const bannerTitle = document.getElementById("startResultTitle");
    const bannerReason = document.getElementById("startResultReason");
    const cluster = document.getElementById("bikeCluster");

    if (startBtn) startBtn.disabled = true;
    try {
      const data = await apiRequest("/api/start-request", { method: "POST" });
      syncUI(data.state);

      if (banner && bannerTitle && bannerReason) {
        banner.classList.remove("granted", "denied");
        banner.classList.add(data.granted ? "granted" : "denied");
        bannerTitle.innerHTML = data.granted
          ? '<i class="bi bi-check-circle-fill me-2"></i>START PERMISSION GRANTED'
          : '<i class="bi bi-shield-x me-2"></i>START PERMISSION DENIED';
        bannerReason.textContent = data.reason;
      }

      if (cluster) {
        if (!data.granted) {
          cluster.classList.remove("denied-flash");
          void cluster.offsetWidth; // trigger reflow to restart shake animation
          cluster.classList.add("denied-flash");
          setTimeout(() => cluster.classList.remove("denied-flash"), 900);
        }
      }

      playTone(data.granted ? "granted" : "denied");
      showToast(
        `${data.result_message} (Logged as Test #${data.entry.id})`,
        data.granted ? "success" : "error"
      );
      await refreshRecentHistory();
      await refreshFullHistory();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      if (startBtn) startBtn.disabled = false;
    }
  }

  async function stopSimulatedEngine() {
    try {
      const data = await apiRequest("/api/stop-engine", { method: "POST" });
      syncUI(data.state);
      const banner = document.getElementById("startResultBanner");
      const bannerTitle = document.getElementById("startResultTitle");
      const bannerReason = document.getElementById("startResultReason");
      if (banner && bannerTitle && bannerReason) {
        banner.classList.remove("granted", "denied");
        bannerTitle.innerHTML = '<i class="bi bi-stop-circle-fill me-2 text-info"></i>BIKE STOPPED — STANDBY';
        bannerReason.textContent = "Engine turned OFF safely and simulated speed reset to 0 km/h.";
      }
      playTone("click");
      showToast(data.message, "info");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function setBikeSpeed(payload) {
    try {
      const data = await apiRequest("/api/speed", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      syncUI(data.state);
      if (data.state.is_overspeed) {
        playTone("denied");
        showToast(data.message, "error");
      } else {
        playTone("click");
        showToast(data.message, "success");
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function setSpeedLimit(limitVal) {
    const parsed = Number(limitVal);
    if (!Number.isFinite(parsed) || parsed < 20 || parsed > 120) {
      showToast("Speed limit must be between 20 and 120 km/h.", "error");
      return;
    }
    try {
      const data = await apiRequest("/api/speed-limit", {
        method: "POST",
        body: JSON.stringify({ limit: Math.round(parsed) }),
      });
      syncUI(data.state);
      playTone(data.state.is_overspeed ? "denied" : "click");
      showToast(data.message, data.state.is_overspeed ? "error" : "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function copyEsp32Code() {
    const pre = document.getElementById("esp32CodeBlock");
    if (!pre) return;
    try {
      await navigator.clipboard.writeText(pre.textContent || "");
      showToast("ESP32 Arduino code copied to clipboard!", "success");
    } catch (_err) {
      showToast("Select code and press Ctrl+C to copy.", "info");
    }
  }

  async function checkBikeSpeed() {
    try {
      const data = await apiRequest("/api/state");
      syncUI(data.state);
      const s = data.state;
      const checkTime = document.querySelector("[data-bind='speed-check-time']");
      if (checkTime) {
        checkTime.textContent = `Checked @ ${new Date().toLocaleTimeString()}`;
      }
      if (!s.engine_running) {
        playTone("click");
        showToast("Speed Check: Bike is OFF (0 km/h). Start the bike first.", "info");
      } else {
        const msg =
          `Speed Check: ${s.speed_kmh} km/h | Gear ${s.gear} | ${Number(s.rpm).toLocaleString()} RPM | ` +
          `${s.speed_zone_label} (Top: ${s.max_speed_kmh} km/h)`;
        playTone(s.is_overspeed ? "denied" : "granted");
        showToast(msg, s.is_overspeed ? "error" : "success");
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function deleteHistoryRow(entryId) {
    try {
      const data = await apiRequest(`/api/history/${entryId}`, { method: "DELETE" });
      syncUI(data.state);
      await refreshFullHistory();
      await refreshRecentHistory();
      showToast(data.message, "info");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function performReset(clearHistory) {
    try {
      const data = await apiRequest("/api/reset", {
        method: "POST",
        body: JSON.stringify({ clear_history: clearHistory }),
      });
      syncUI(data.state);

      const banner = document.getElementById("startResultBanner");
      const bannerTitle = document.getElementById("startResultTitle");
      const bannerReason = document.getElementById("startResultReason");
      if (banner && bannerTitle && bannerReason) {
        banner.classList.remove("granted", "denied");
        bannerTitle.innerHTML = '<i class="bi bi-arrow-counterclockwise me-2"></i>SYSTEM RESET — STANDBY';
        bannerReason.textContent = "Helmet reset to OFF. Press BIKE START to run a new test.";
      }

      await refreshFullHistory();
      await refreshRecentHistory();
      playTone("click");
      showToast(data.message, "success");

      // Hide Bootstrap modal if open
      const modalEl = document.getElementById("resetModal");
      if (modalEl && window.bootstrap) {
        const instance = window.bootstrap.Modal.getInstance(modalEl);
        if (instance) instance.hide();
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // ---------------------------------------------------------------------------
  // Progressive Web App (PWA) Install & Service Worker
  // ---------------------------------------------------------------------------
  function setupPWA() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {
        // Ignore registration errors in restricted browser contexts
      });
    }

    const topbarBtn = document.getElementById("topbarInstallBtn");
    const statusNote = document.getElementById("pwaStatusNote");
    const isStandalone =
      window.matchMedia("(display-mode: standalone)").matches ||
      window.navigator.standalone === true;

    if (isStandalone) {
      document.querySelectorAll("[data-bind='pwa-install-label']").forEach((el) => {
        el.textContent = "App Installed";
      });
      if (statusNote) {
        statusNote.innerHTML = '<i class="bi bi-check-circle-fill text-success me-1"></i>Running in installed standalone app mode!';
      }
      return;
    }

    window.addEventListener("beforeinstallprompt", (event) => {
      event.preventDefault();
      deferredInstallPrompt = event;
      if (topbarBtn) topbarBtn.classList.remove("d-none");
      if (statusNote) {
        statusNote.innerHTML = '<i class="bi bi-check-circle-fill text-success me-1"></i>Ready to install! Click the button above.';
      }
    });

    window.addEventListener("appinstalled", () => {
      deferredInstallPrompt = null;
      if (topbarBtn) topbarBtn.classList.add("d-none");
      document.querySelectorAll("[data-bind='pwa-install-label']").forEach((el) => {
        el.textContent = "App Installed";
      });
      if (statusNote) {
        statusNote.innerHTML = '<i class="bi bi-check-circle-fill text-success me-1"></i>Smart Helmet App installed successfully!';
      }
      showToast("Smart Helmet App installed! Check your Start Menu / Desktop.", "success");
    });
  }

  async function triggerInstallPWA() {
    if (deferredInstallPrompt) {
      deferredInstallPrompt.prompt();
      const choice = await deferredInstallPrompt.userChoice.catch(() => ({ outcome: "dismissed" }));
      if (choice.outcome === "accepted") {
        showToast("Installing Smart Helmet App...", "success");
      } else {
        showToast("Install cancelled. You can install anytime from this page.", "info");
      }
      deferredInstallPrompt = null;
      const topbarBtn = document.getElementById("topbarInstallBtn");
      if (topbarBtn) topbarBtn.classList.add("d-none");
      return;
    }

    const isStandalone =
      window.matchMedia("(display-mode: standalone)").matches ||
      window.navigator.standalone === true;

    if (isStandalone) {
      showToast("Smart Helmet is already running as an installed app!", "success");
      return;
    }

    showToast(
      "Use your browser menu (Chrome/Edge: Install page as app icon in the address bar) or download SmartHelmet-App.zip below.",
      "info"
    );
  }

  // ---------------------------------------------------------------------------
  // Event Binding
  // ---------------------------------------------------------------------------
  function bindEvents() {
    // Delegated click handler for all simulation buttons across pages
    document.addEventListener("click", (event) => {
      const actionBtn = event.target.closest("[data-action]");
      if (actionBtn) {
        const action = actionBtn.getAttribute("data-action");
        if (action === "helmet-on") setHelmet(true);
        else if (action === "helmet-off") setHelmet(false);
        else if (action === "toggle-auto-start") toggleAutoStart();
        else if (action === "start-request") triggerStartRequest();
        else if (action === "stop-engine") stopSimulatedEngine();
        else if (action === "speed-delta") {
          const delta = Number(actionBtn.getAttribute("data-delta") || "0");
          setBikeSpeed({ delta });
        } else if (action === "speed-set") {
          const speed = Number(actionBtn.getAttribute("data-speed") || "0");
          setBikeSpeed({ speed });
        } else if (action === "speed-limit-preset") {
          const lim = Number(actionBtn.getAttribute("data-limit") || "80");
          setSpeedLimit(lim);
        } else if (action === "apply-speed-limit") {
          const inp = document.getElementById("speedLimitInput");
          if (inp) setSpeedLimit(inp.value);
        } else if (action === "copy-esp32-code") {
          copyEsp32Code();
        } else if (action === "check-speed") checkBikeSpeed();
        else if (action === "install-pwa") triggerInstallPWA();
        else if (action === "confirm-reset-all") performReset(true);
        else if (action === "confirm-reset-sensors") performReset(false);
        return;
      }

      const deleteBtn = event.target.closest("[data-delete-id]");
      if (deleteBtn) {
        const id = Number(deleteBtn.getAttribute("data-delete-id"));
        if (Number.isFinite(id) && id > 0) {
          deleteHistoryRow(id);
        }
        return;
      }

      const filterBtn = event.target.closest("[data-filter]");
      if (filterBtn) {
        currentFilter = filterBtn.getAttribute("data-filter") || "all";
        document.querySelectorAll("[data-filter]").forEach((b) => {
          b.classList.toggle("active-choice", b === filterBtn);
        });
        refreshFullHistory();
      }
    });

    // Sound toggle
    const soundBtn = document.getElementById("soundToggleBtn");
    if (soundBtn) {
      soundBtn.addEventListener("click", () => {
        const next = !isSoundEnabled();
        setSoundEnabled(next);
        showToast(next ? "Audio alerts enabled" : "Audio alerts muted", "info");
        if (next) playTone("click");
      });
    }

    // History search input
    const searchInput = document.getElementById("historySearchInput");
    if (searchInput) {
      searchInput.addEventListener("input", () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(refreshFullHistory, 180);
      });
    }

    // Live Speed Slider control
    const speedSlider = document.getElementById("speedSlider");
    if (speedSlider) {
      speedSlider.addEventListener("input", () => {
        const val = Number(speedSlider.value);
        // Immediate local needle & readout preview while dragging
        const speedNeedle = document.getElementById("speedNeedle");
        const speedText = document.getElementById("clusterSpeed");
        if (speedNeedle) speedNeedle.style.transform = `rotate(${-120 + val * 2}deg)`;
        if (speedText) speedText.textContent = String(val);
        clearTimeout(speedSliderTimer);
        speedSliderTimer = setTimeout(() => setBikeSpeed({ speed: val }), 140);
      });
    }

    // Keyboard shortcuts on Simulation Control page (W/Up = +5, S/Down = -5, Space = Brake 0)
    document.addEventListener("keydown", (event) => {
      if (!document.getElementById("bikeCluster")) return;
      const tag = event.target?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select") return;
      if (!lastKnownState || !lastKnownState.engine_running) return;

      if (event.key === "ArrowUp" || event.key === "w" || event.key === "W") {
        event.preventDefault();
        setBikeSpeed({ delta: 5 });
      } else if (event.key === "ArrowDown" || event.key === "s" || event.key === "S") {
        event.preventDefault();
        setBikeSpeed({ delta: -5 });
      } else if (event.key === " ") {
        event.preventDefault();
        setBikeSpeed({ speed: 0 });
      }
    });

    // Mobile sidebar toggle
    const menuBtn = document.getElementById("mobileMenuBtn");
    const sidebar = document.getElementById("sidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const closeSidebar = () => {
      if (sidebar) sidebar.classList.remove("open");
      if (backdrop) backdrop.classList.remove("show");
    };
    if (menuBtn && sidebar && backdrop) {
      menuBtn.addEventListener("click", () => {
        sidebar.classList.toggle("open");
        backdrop.classList.toggle("show");
      });
      backdrop.addEventListener("click", closeSidebar);
    }
  }

  // ---------------------------------------------------------------------------
  // Initialize on Page Load
  // ---------------------------------------------------------------------------
  document.addEventListener("DOMContentLoaded", () => {
    updateSoundButtonUI();
    startClock();
    setupPWA();
    bindEvents();

    // Hydrate initial state immediately from server-embedded JSON if available
    if (window.INITIAL_APP_STATE) {
      syncUI(window.INITIAL_APP_STATE);
    }

    // Also fetch latest state from backend API and poll live so physical ESP32 IR updates show instantly
    apiRequest("/api/state")
      .then((data) => syncUI(data.state))
      .catch(() => {});

    setInterval(() => {
      if (document.hidden) return;
      apiRequest("/api/state")
        .then((data) => {
          const prev = lastKnownState;
          syncUI(data.state);
          if (
            prev &&
            (prev.helmet_detected !== data.state.helmet_detected ||
              prev.engine_running !== data.state.engine_running)
          ) {
            refreshRecentHistory();
            refreshFullHistory();
          }
        })
        .catch(() => {});
    }, 1800);
  });
})();
