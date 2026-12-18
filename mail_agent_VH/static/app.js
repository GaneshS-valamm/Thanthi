(() => {
  "use strict";

  const SETTINGS_STORAGE_KEY = "vh_mailer_settings_v1";
  const NOTES_STORAGE_KEY = "vh_saved_ai_notes_v1";
  const RECIPIENTS_STORAGE_KEY = "vh_saved_recipients_v1";

  const state = {
    serverConfig: null,
    headers: [],
    emailColumn: null,
    firstnameColumn: null,
    noteColumn: "",
    rows: [],
    sampleLeadNote: "Met at GITEX Dubai booth, loved our digital human avatar demo for customer onboarding, asked about Arabic and English support plus pilot pricing.",
    previewIndex: 0,
    htmlMode: false,
    attachments: [],
    activeCampaignId: null,
    pollTimer: null,
    providerSettings: {
      provider: "",
      smtp_host: "",
      smtp_port: "",
      smtp_username: "",
      smtp_password: "",
      smtp_use_tls: null,
      smtp_use_ssl: null,
      resend_api_key: "",
      sendgrid_api_key: "",
    },
    aiSettings: {
      ai_provider: "auto",
      gemini_api_key: "",
      gemini_model: "gemini-3.5-flash-lite",
      vertex_project_id: "",
      vertex_location: "us-central1",
      vertex_api_key: "",
      vertex_model: "gemini-3.5-flash-lite",
      openai_api_key: "",
    },
  };

  // DOM helpers
  const $ = (id) => document.getElementById(id);

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function isValidEmail(email) {
    return /^[^@\s,;<>()\[\]\\\"']+@[^@\s,;<>()\[\]\\\"']+\.[^@\s,;<>()\[\]\\\"']{2,}$/.test(
      (email || "").trim()
    );
  }

  const WARMUP_TEMPLATE = {
    subject: "Great meeting you at GITEX Dubai, {{firstname|there}}",
    html:
      '<p>Hi {{firstname|there}},</p>' +
      '<p>Thanks for stopping by the <strong>Virtualizing Humans</strong> booth at <strong>GITEX Dubai</strong> — it was great meeting you.</p>' +
      '<p>{{note}}</p>' +
      '<p>Following up briefly on what we shared: at <strong>Virtualizing Humans</strong>, we run cloud, SaaS, email, and DNS management as a fully managed service for {{company|your team}}, powered by the <strong>CheckRed</strong> platform — giving your team enterprise-grade visibility without having to staff or operate another tool yourselves.</p>' +
      '<p>If you are exploring ways to simplify cloud and SaaS operations this quarter, I would be glad to share our short one-page overview or jump on a quick 15-minute call. Just reply here or write to <a href="mailto:askus@virtualizinghumans.ai">askus@virtualizinghumans.ai</a>.</p>' +
      '<p>Good to have met you,</p>' +
      '<p>The Virtualizing Humans Team</p>',
  };

  const DRAFT_1_TEMPLATE = {
    subject: "Great meeting you at GITEX Dubai, {{firstname|there}} — Virtualizing Humans",
    html:
      '<p>Hi {{firstname|there}},</p>' +
      '<p>Thanks for stopping by the <strong>Virtualizing Humans</strong> stall at <strong>GITEX Dubai</strong>, it was a pleasure meeting you. Sending this quick note so you have a one-page view of what we do and where we might be useful to you.</p>' +
      '<p>{{note}}</p>' +
      '<p>At <strong>Virtualizing Humans</strong>, we run cybersecurity as a fully managed service for enterprises. That means we monitor, identify, manage and mitigate risk across your cloud infrastructure, SaaS applications, DNS, email, digital identities and external digital assets, all from a single pane of glass. Our managed service is powered by <strong>CheckRed Security</strong>, so you get an enterprise grade platform behind you without needing to staff or operate it yourself.</p>' +
      '<p>A quick view of what we deliver as your MSP:</p>' +
      '<p><strong>1. SaaS Security Posture Management (SSPM)</strong><br>We monitor and secure your SaaS stack, including Microsoft 365, Salesforce and other enterprise platforms, by identifying misconfigurations, excessive permissions, vulnerabilities and compliance gaps.</p>' +
      '<p><strong>2. DNS Security Posture Management (DNSPM)</strong><br>We watch your DNS infrastructure, domains and configurations for vulnerabilities, misconfigurations, suspicious changes and DNS based threats.</p>' +
      '<p><strong>3. Cloud Native Application Protection (CNAPP)</strong><br>Full visibility and posture management across AWS, Azure and your cloud native environments, with continuous tracking of misconfigurations, workload risks and identity exposures.</p>' +
      '<p><strong>4. DDoS Protection Management (DDoSPM)</strong><br>We assess your DDoS exposure, monitor attack risks, and benchmark the resilience of your internet facing infrastructure and services.</p>' +
      '<p><strong>5. Email Security</strong><br>We protect your enterprise email environment against phishing, spoofing, malicious attachments, impersonation and email based threats.</p>' +
      '<p><strong>6. Compliance Management</strong><br>Centralized dashboards, risk assessments and continuous monitoring against the regulatory and security frameworks that apply to your business.</p>' +
      '<p><strong>7. Certificate Management</strong><br>We monitor your digital certificates, SSL and TLS expiry, validity and configuration risks, so certificate related outages and exposures do not surprise you.</p>' +
      '<p><strong>8. Post Quantum Cryptography Monitoring (PQC)</strong><br>We help you assess cryptographic exposure, identify vulnerable encryption dependencies and prepare for migration toward quantum resistant cryptography.</p>' +
      '<p><strong>9. Brand Identity Protection</strong><br>Continuous monitoring of your digital brand exposure, including domain impersonation, fraudulent websites, phishing domains and brand abuse that can affect customer trust and corporate reputation.</p>' +
      '<p><strong>10. One Platform, Multiple Services, White Label and OEM Ready</strong><br>If you are an MSSP, SI or OEM, we offer the full stack (CNAPP, SSPM, DNSPM, DDoSPM, Email Security, Compliance, Certificate Management, PQC Monitoring and Brand Identity Protection) under your own brand.</p>' +
      '<p>If any of the above lines up with what you are working on, happy to set up a short call and go deeper on the pieces that matter most to you. Reply to this email or reach us at <a href="mailto:askus@virtualizinghumans.ai">askus@virtualizinghumans.ai</a> and we will take it from there.</p>' +
      '<p>Good to have met you,</p>' +
      '<p>The Virtualizing Humans Team</p>',
  };

  const DRAFT_2_TEMPLATE = {
    subject: "Great connecting at GITEX Dubai, {{firstname|there}} — VirtualizingHumans.ai",
    html:
      '<p>Hi {{firstname|there}},</p>' +
      '<p>Thank you for taking the time to visit our stall at <strong>GITEX Dubai</strong>. It was a pleasure connecting with you and learning about your interests.</p>' +
      '<p>{{note}}</p>' +
      '<p>At <strong>VirtualizingHumans.ai</strong>, we build and secure role-based AI agents for organisations of every size, from small teams and growing businesses to large enterprises. Each agent is designed to do a specific job in your organisation, much like a team member. It handles the routine, repetitive work of that role, and your people stay in charge of the decisions that need judgment.</p>' +
      '<p>What sets us apart is that we bring AI agent platform development and agentic security together. Through our <strong>SABER</strong> platform, we help organisations build and customise AI agents, with capabilities spanning agent red teaming, runtime security, AI observability and end to end Non Human Identity security. This enables organisations to automate operational workflows while keeping their agents, actions and identities secure.</p>' +
      '<p>We would be glad to continue our conversation and explore how these capabilities could be relevant to your organisation. Please let us know a convenient time to connect.</p>' +
      '<p>Looking forward to staying in touch.</p>' +
      '<p>Best regards,<br>Team VirtualizingHumans.ai<br><a href="mailto:askus@virtualizinghumans.ai">askus@virtualizinghumans.ai</a><br><a href="https://virtualizinghumans.ai">virtualizinghumans.ai</a></p>',
  };

  const SPAM_TRIGGER_TERMS = [
    "phishing",
    "spoofing",
    "malicious attachments",
    "fraudulent websites",
    "ddos",
    "impersonation",
    "brand abuse",
    "vulnerabilities",
    "attack risks",
    "excessive permissions",
    "urgent",
    "guaranteed",
    "act now",
  ];

  function updateDeliverabilityHint() {
    const el = $("deliverabilityCheckHint");
    if (!el) return;
    const tmp = document.createElement("div");
    tmp.innerHTML = getEditorHtml();
    const plain = `${$("subjectInput").value} ${tmp.textContent || ""}`.toLowerCase();
    const hits = SPAM_TRIGGER_TERMS.filter((term) => plain.includes(term));
    const words = plain.trim() ? plain.trim().split(/\s+/).length : 0;
    if (hits.length === 0) {
      el.innerHTML = `<span style="color:#15803d;font-weight:600;">Deliverability Check:</span> Inbox-safe (${words} words, 0 spam-trigger keywords detected).`;
    } else {
      el.innerHTML = `<span style="color:#b45309;font-weight:600;">Deliverability Warning:</span> ${words} words · ${hits.length} filter-sensitive term(s) (${escapeHtml(hits.slice(0, 5).join(", "))}${hits.length > 5 ? ", ..." : ""}). Consider sending <strong>Warm-Up (Inbox Safe)</strong> first.`;
    }
  }

  function applyTemplatePreset(preset) {
    $("subjectInput").value = preset.subject;
    setEditorHtml(preset.html);
    updateDeliverabilityHint();
    schedulePreview();
  }

  function getAttachmentsPayload() {
    return state.attachments.map((a) => ({
      filename: a.filename,
      content_base64: a.content_base64,
      content_type: a.content_type || "application/octet-stream",
    }));
  }

  function formatFileSize(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function readFileAsBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const res = String(reader.result || "");
        const idx = res.indexOf(",");
        resolve(idx >= 0 ? res.slice(idx + 1) : res);
      };
      reader.onerror = () => reject(new Error(`Could not read ${file.name}`));
      reader.readAsDataURL(file);
    });
  }

  function renderAttachmentsList() {
    const listEl = $("attachmentsList");
    const previewRow = $("previewAttachmentsRow");
    const previewSpan = $("previewAttachments");
    if (!listEl) return;

    if (!state.attachments.length) {
      listEl.innerHTML =
        '<span class="muted-sm">No files attached. Drag &amp; drop files here or click Add Attachment (max 10 MB/file, 20 MB total).</span>';
      if (previewRow) previewRow.classList.add("hidden");
      return;
    }

    listEl.innerHTML = "";
    state.attachments.forEach((att, idx) => {
      const chip = document.createElement("div");
      chip.className = "attachment-chip";
      chip.innerHTML = `
        <span>📎 ${escapeHtml(att.filename)}</span>
        <span class="att-size">(${formatFileSize(att.size)})</span>
        <button type="button" class="att-remove" title="Remove attachment" aria-label="Remove ${escapeHtml(att.filename)}">✕</button>
      `;
      chip.querySelector(".att-remove").addEventListener("click", () => {
        state.attachments.splice(idx, 1);
        renderAttachmentsList();
      });
      listEl.appendChild(chip);
    });

    if (previewRow && previewSpan) {
      previewSpan.textContent = state.attachments.map((a) => `${a.filename} (${formatFileSize(a.size)})`).join(", ");
      previewRow.classList.remove("hidden");
    }
  }

  async function handleAttachmentFiles(fileList) {
    const MAX_FILE = 10 * 1024 * 1024;
    const MAX_TOTAL = 20 * 1024 * 1024;
    let totalBytes = state.attachments.reduce((acc, a) => acc + a.size, 0);

    for (const file of Array.from(fileList || [])) {
      if (file.size > MAX_FILE) {
        alert(`"${file.name}" exceeds the 10 MB per-file limit.`);
        continue;
      }
      if (totalBytes + file.size > MAX_TOTAL) {
        alert("Total attachments exceed the 20 MB combined limit.");
        break;
      }
      const b64 = await readFileAsBase64(file);
      const existingIdx = state.attachments.findIndex((a) => a.filename === file.name);
      const item = {
        filename: file.name,
        size: file.size,
        content_type: file.type || "application/octet-stream",
        content_base64: b64,
      };
      if (existingIdx >= 0) {
        totalBytes = totalBytes - state.attachments[existingIdx].size + file.size;
        state.attachments[existingIdx] = item;
      } else {
        totalBytes += file.size;
        state.attachments.push(item);
      }
    }
    renderAttachmentsList();
  }

  function getEditorHtml() {
    if (state.htmlMode) {
      return $("htmlSourceEditor").value;
    }
    return $("richEditor").innerHTML;
  }

  function setEditorHtml(html) {
    $("richEditor").innerHTML = html;
    $("htmlSourceEditor").value = html;
  }

  function getProviderOverridesPayload() {
    const p = state.providerSettings;
    const payload = {};
    if (p.provider) payload.provider = p.provider;
    if (p.smtp_host) payload.smtp_host = p.smtp_host;
    if (p.smtp_port) payload.smtp_port = Number(p.smtp_port);
    if (p.smtp_username) payload.smtp_username = p.smtp_username;
    if (p.smtp_password) payload.smtp_password = p.smtp_password;
    if (typeof p.smtp_use_tls === "boolean") payload.smtp_use_tls = p.smtp_use_tls;
    if (typeof p.smtp_use_ssl === "boolean") payload.smtp_use_ssl = p.smtp_use_ssl;
    if (p.resend_api_key) payload.resend_api_key = p.resend_api_key;
    if (p.sendgrid_api_key) payload.sendgrid_api_key = p.sendgrid_api_key;
    return payload;
  }

  function getAiOverridesPayload() {
    const a = state.aiSettings;
    const payload = { ai_provider: a.ai_provider || "auto" };
    if (a.gemini_api_key) payload.gemini_api_key = a.gemini_api_key;
    if (a.gemini_model) payload.gemini_model = a.gemini_model;
    if (a.vertex_project_id) payload.vertex_project_id = a.vertex_project_id;
    if (a.vertex_location) payload.vertex_location = a.vertex_location;
    if (a.vertex_api_key) payload.vertex_api_key = a.vertex_api_key;
    if (a.vertex_model) payload.vertex_model = a.vertex_model;
    if (a.openai_api_key) payload.openai_api_key = a.openai_api_key;
    return payload;
  }

  function updateAiProviderBadge() {
    const badge = $("aiProviderBadge");
    if (!badge) return;
    const cfg = state.serverConfig || {};
    const a = state.aiSettings;
    let label = "AI: Local Smart Crisp";
    let cls = "status-pill status-neutral";
    const mode = a.ai_provider || cfg.ai_provider || "auto";

    if (mode === "vertex" || (mode === "auto" && (a.vertex_api_key || cfg.vertex_configured))) {
      label = "AI: Vertex AI Ready";
      cls = "status-pill status-info";
    } else if (mode === "gemini" || (mode === "auto" && (a.gemini_api_key || cfg.gemini_configured))) {
      label = "AI: Gemini Ready";
      cls = "status-pill status-info";
    } else if (mode === "openai" || (mode === "auto" && (a.openai_api_key || cfg.openai_configured))) {
      label = "AI: OpenAI Ready";
      cls = "status-pill status-info";
    }
    badge.textContent = label;
    badge.className = cls;
  }

  function effectiveProvider() {
    return state.providerSettings.provider || (state.serverConfig && state.serverConfig.mail_provider) || "smtp";
  }

  function updateProviderBadge() {
    const pill = $("providerStatusPill");
    const cfg = state.serverConfig;
    const provider = effectiveProvider();
    const ps = state.providerSettings;

    if (!cfg) {
      pill.textContent = "Checking mail config...";
      pill.className = "status-pill status-neutral";
      return;
    }

    let ready = false;
    if (provider === "dry_run") {
      ready = true;
    } else if (provider === "smtp") {
      const hasHost = Boolean(ps.smtp_host || cfg.smtp_host);
      const hasUser = Boolean(ps.smtp_username || cfg.smtp_username);
      const hasPass = Boolean(ps.smtp_password || cfg.smtp_password_configured);
      ready = hasHost && hasUser && hasPass;
    } else if (provider === "resend") {
      ready = Boolean(ps.resend_api_key || cfg.resend_configured);
    } else if (provider === "sendgrid") {
      ready = Boolean(ps.sendgrid_api_key || cfg.sendgrid_configured);
    }

    const labelMap = {
      smtp: "SMTP",
      resend: "Resend API",
      sendgrid: "SendGrid API",
      dry_run: "Dry Run (Test Mode)",
    };

    if (ready) {
      pill.textContent = `${labelMap[provider] || provider} · Ready`;
      pill.className = provider === "dry_run" ? "status-pill status-warning" : "status-pill status-success";
    } else {
      pill.textContent = `${labelMap[provider] || provider} · Needs Credentials`;
      pill.className = "status-pill status-warning";
    }
  }

  function loadStoredSettings() {
    try {
      const raw = localStorage.getItem(SETTINGS_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed.providerSettings) {
          Object.assign(state.providerSettings, parsed.providerSettings);
        } else {
          Object.assign(state.providerSettings, parsed);
        }
        if (parsed.aiSettings) {
          Object.assign(state.aiSettings, parsed.aiSettings);
          if (state.aiSettings.gemini_model === "gemini-2.5-flash") {
            state.aiSettings.gemini_model = "gemini-3.5-flash-lite";
          }
          if (state.aiSettings.vertex_model === "gemini-2.5-flash") {
            state.aiSettings.vertex_model = "gemini-3.5-flash-lite";
          }
        }
      }
    } catch {
      // ignore storage errors
    }
  }

  function persistSettings() {
    try {
      localStorage.setItem(
        SETTINGS_STORAGE_KEY,
        JSON.stringify({
          providerSettings: state.providerSettings,
          aiSettings: state.aiSettings,
        })
      );
    } catch {
      // ignore storage errors
    }
  }

  function loadSavedNotesMap() {
    try {
      const raw = localStorage.getItem(NOTES_STORAGE_KEY);
      if (!raw) return {};
      const parsed = JSON.parse(raw);
      return parsed && typeof parsed === "object" ? parsed : {};
    } catch {
      return {};
    }
  }

  function saveSavedNotesMap(notesMap) {
    try {
      localStorage.setItem(NOTES_STORAGE_KEY, JSON.stringify(notesMap || {}));
    } catch {
      // ignore storage errors
    }
  }

  function saveNoteForEmail(email, noteText) {
    const key = String(email || "").trim().toLowerCase();
    if (!key) return;
    const map = loadSavedNotesMap();
    const cleaned = String(noteText || "").trim();
    if (cleaned) {
      map[key] = cleaned;
    } else {
      delete map[key];
    }
    saveSavedNotesMap(map);
  }

  function persistRecipientsState() {
    try {
      if (!state.rows.length) {
        localStorage.removeItem(RECIPIENTS_STORAGE_KEY);
        return;
      }
      localStorage.setItem(
        RECIPIENTS_STORAGE_KEY,
        JSON.stringify({
          headers: state.headers,
          emailColumn: state.emailColumn,
          firstnameColumn: state.firstnameColumn,
          noteColumn: state.noteColumn,
          rows: state.rows,
        })
      );
    } catch {
      // ignore storage errors
    }
  }

  function loadStoredRecipientsState() {
    try {
      const raw = localStorage.getItem(RECIPIENTS_STORAGE_KEY);
      if (!raw) return false;
      const parsed = JSON.parse(raw);
      if (!parsed || !Array.isArray(parsed.rows) || !parsed.rows.length) return false;
      state.headers = parsed.headers || [];
      state.emailColumn = parsed.emailColumn || state.headers[0] || null;
      state.firstnameColumn = parsed.firstnameColumn || state.headers[0] || null;
      state.noteColumn = parsed.noteColumn || "";
      state.rows = parsed.rows;
      state.previewIndex = 0;

      const savedNotes = loadSavedNotesMap();
      for (const row of state.rows) {
        const key = String(row.email || "").trim().toLowerCase();
        if (key && !String(row.note || "").trim() && savedNotes[key]) {
          row.note = savedNotes[key];
          if (state.noteColumn && row.data) row.data[state.noteColumn] = row.note;
        }
      }

      updatePasteHeaderHint();
      populateColumnSelectors();
      renderMergeTagChips();
      renderRecipientsUI();
      syncNoteBoxWithActiveRecipient();
      return true;
    } catch {
      return false;
    }
  }

  function updatePasteHeaderHint() {
    const el = $("pasteFixedHeader");
    if (!el) return;
    el.textContent = state.headers.length ? state.headers.join(",") : "firstname,email,company";
  }

  async function fetchServerConfig() {
    const resp = await fetch("/api/config");
    const cfg = await resp.json();
    state.serverConfig = cfg;

    if (!$("fromNameInput").value) $("fromNameInput").value = cfg.default_from_name;
    if (cfg.default_from_name) $("fromNameInput").value = cfg.default_from_name;
    if (cfg.default_from_email) $("fromEmailInput").value = cfg.default_from_email;
    if (cfg.default_reply_to) $("replyToInput").value = cfg.default_reply_to;
    $("delaySecondsInput").value = cfg.send_delay_seconds ?? 0.5;

    if (!state.providerSettings.provider) {
      state.providerSettings.provider = cfg.mail_provider || "smtp";
      state.providerSettings.smtp_host = cfg.smtp_host || "";
      state.providerSettings.smtp_port = cfg.smtp_port || 587;
      state.providerSettings.smtp_username = cfg.smtp_username || "";
      state.providerSettings.smtp_use_tls = cfg.smtp_use_tls;
      state.providerSettings.smtp_use_ssl = cfg.smtp_use_ssl;
    }

    updateProviderBadge();
    updateAiProviderBadge();
    syncNoteBoxWithActiveRecipient();
    await refreshPreview();
  }

  // Recipient validation & rendering
  function recomputeRowStatuses() {
    const seen = new Set();
    let valid = 0;
    let invalid = 0;
    let duplicates = 0;
    let missingFirstname = 0;
    let withNote = 0;

    for (const row of state.rows) {
      if ((row.note || "").trim()) withNote += 1;
      const email = (row.email || "").trim();
      const firstname = (row.firstname || "").trim();
      const warnings = [];
      let isDup = false;
      const emailOk = Boolean(email) && isValidEmail(email);

      if (!email) {
        warnings.push("Missing email");
      } else if (!emailOk) {
        warnings.push("Invalid email");
      } else {
        const lower = email.toLowerCase();
        if (seen.has(lower)) {
          isDup = true;
          warnings.push("Duplicate email");
        } else {
          seen.add(lower);
        }
      }

      if (!firstname) {
        warnings.push("Missing first name");
        missingFirstname += 1;
      }

      row.duplicate = isDup;
      row.valid = emailOk && !isDup;
      row.warnings = warnings;

      if (row.valid) valid += 1;
      else if (isDup) duplicates += 1;
      else invalid += 1;
    }

    return {
      total: state.rows.length,
      valid,
      invalid,
      duplicates,
      missing_firstname: missingFirstname,
      with_note: withNote,
    };
  }

  function applyCsvPayload(data, options = {}) {
    const replaceExisting = Boolean(options.replace) || state.rows.length === 0;
    const savedNotes = loadSavedNotesMap();

    const applySavedNote = (row) => {
      const key = String(row.email || "").trim().toLowerCase();
      if (key && !String(row.note || "").trim() && savedNotes[key]) {
        row.note = savedNotes[key];
        if (state.noteColumn && row.data) row.data[state.noteColumn] = row.note;
      }
    };

    const incomingRows = data.rows || [];
    if (replaceExisting) {
      state.headers = [...(data.headers || [])];
      state.emailColumn = data.detected_email_column || state.headers[0] || null;
      state.firstnameColumn = data.detected_firstname_column || state.headers[0] || null;
      state.noteColumn = data.detected_note_column || "";
      state.rows = incomingRows;
      state.previewIndex = 0;
      state.rows.forEach((row, idx) => {
        row.row_index = idx + 1;
        applySavedNote(row);
      });
    } else {
      for (const h of data.headers || []) {
        if (!state.headers.includes(h)) state.headers.push(h);
      }
      if (!state.noteColumn && data.detected_note_column) {
        state.noteColumn = data.detected_note_column;
      }
      for (const incoming of incomingRows) {
        const mergedData = { ...(incoming.data || {}) };
        if (state.emailColumn && !mergedData[state.emailColumn] && incoming.email) {
          mergedData[state.emailColumn] = incoming.email;
        }
        if (state.firstnameColumn && !mergedData[state.firstnameColumn] && incoming.firstname) {
          mergedData[state.firstnameColumn] = incoming.firstname;
        }
        if (state.noteColumn && !mergedData[state.noteColumn] && incoming.note) {
          mergedData[state.noteColumn] = incoming.note;
        }
        const newRow = {
          row_index: state.rows.length + 1,
          email: incoming.email || "",
          firstname: incoming.firstname || "",
          note: incoming.note || "",
          data: mergedData,
        };
        applySavedNote(newRow);
        state.rows.push(newRow);
      }
      const fb = $("batchCrispFeedback");
      if (fb) {
        fb.textContent = `Queued ${incomingRows.length} row(s) at the end of your list (Total: ${state.rows.length}).`;
        fb.className = "feedback-line feedback-ok";
      }
    }

    updatePasteHeaderHint();
    populateColumnSelectors();
    renderMergeTagChips();
    renderRecipientsUI();
    syncNoteBoxWithActiveRecipient();
    refreshPreview();
    persistRecipientsState();
  }

  function populateColumnSelectors() {
    const emailSel = $("emailColSelect");
    const fnSel = $("firstnameColSelect");
    const noteSel = $("noteColSelect");
    emailSel.innerHTML = "";
    fnSel.innerHTML = "";
    noteSel.innerHTML = "";
    noteSel.add(new Option("None (optional / add manually)", "", false, !state.noteColumn));

    for (const h of state.headers) {
      emailSel.add(new Option(h, h, false, h === state.emailColumn));
      fnSel.add(new Option(h, h, false, h === state.firstnameColumn));
      noteSel.add(new Option(h, h, false, h === state.noteColumn));
    }
  }

  function isFullnameHeader(header) {
    if (!header) return false;
    const norm = header.trim().toLowerCase().replace(/\s+/g, " ");
    if (["full_name", "fullname", "full name", "contact_name", "contact name", "lead_name", "person_name", "name"].includes(norm)) {
      return true;
    }
    return norm.includes("full") && norm.includes("name");
  }

  function extractFirstName(rawValue, fromFullname) {
    const val = String(rawValue || "").trim().replace(/\s+/g, " ");
    if (!val) return "";
    if (!fromFullname) return val;
    const prefixes = new Set(["mr", "mr.", "mrs", "mrs.", "ms", "ms.", "dr", "dr.", "prof", "prof."]);
    const parts = val.split(" ").filter(Boolean);
    while (parts.length && prefixes.has(parts[0].toLowerCase())) {
      parts.shift();
    }
    return parts[0] || val;
  }

  function getRecipientCompany(rec) {
    const d = (rec && rec.data) || {};
    return (
      d.company ||
      d.Company ||
      d.company_account ||
      d.Company_Account ||
      d.company_name ||
      d.organization ||
      d.Organization ||
      d.account ||
      ""
    );
  }

  function remapColumns() {
    const emailCol = $("emailColSelect").value;
    const fnCol = $("firstnameColSelect").value;
    const noteCol = $("noteColSelect").value;
    state.emailColumn = emailCol;
    state.firstnameColumn = fnCol;
    state.noteColumn = noteCol;
    const takeFirst = isFullnameHeader(fnCol);

    const savedNotes = loadSavedNotesMap();
    for (const row of state.rows) {
      row.email = (row.data && row.data[emailCol]) || "";
      row.firstname = extractFirstName((row.data && row.data[fnCol]) || "", takeFirst);
      const colNote = noteCol ? ((row.data && row.data[noteCol]) || "") : "";
      const key = String(row.email || "").trim().toLowerCase();
      row.note = colNote || (key && savedNotes[key]) || row.note || "";
    }
    renderRecipientsUI();
    syncNoteBoxWithActiveRecipient();
    refreshPreview();
    persistRecipientsState();
  }

  function renderMergeTagChips() {
    const bar = $("mergeTagsBar");
    bar.innerHTML = '<span class="muted-sm">Insert tag:</span>';

    const seen = new Set(["firstname", "company", "note", "notes"]);
    const makeChip = (tag) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip-btn";
      btn.textContent = `{{${tag}}}`;
      btn.addEventListener("click", () => insertTagIntoEditor(tag));
      bar.appendChild(btn);
    };

    makeChip("firstname");
    makeChip("company");
    makeChip("note");
    for (const h of state.headers) {
      const norm = h.trim().toLowerCase();
      if (
        !seen.has(norm) &&
        norm !== (state.firstnameColumn || "").toLowerCase() &&
        norm !== (state.noteColumn || "").toLowerCase()
      ) {
        seen.add(norm);
        makeChip(h);
      }
    }
  }

  function renderRecipientsUI() {
    const loadedArea = $("recipientsLoadedArea");
    const hasSavedNotes = Object.keys(loadSavedNotesMap()).length > 0;
    if ($("clearListBtn")) $("clearListBtn").classList.toggle("hidden", !state.rows.length);
    if ($("clearSavedNotesBtn")) $("clearSavedNotesBtn").classList.toggle("hidden", !hasSavedNotes);

    if (!state.rows.length) {
      loadedArea.classList.add("hidden");
      $("launchSummaryText").textContent = "Upload a CSV with recipients above to enable one-click sending.";
      $("sendCampaignBtn").disabled = true;
      $("sendCampaignBtn").textContent = "Send Emails Now";
      populatePreviewSelector();
      return;
    }

    loadedArea.classList.remove("hidden");
    const summary = recomputeRowStatuses();

    $("csvSummaryStrip").innerHTML = `
      <div class="summary-chip">Total: ${summary.total}</div>
      <div class="summary-chip status-success">Ready to Send: ${summary.valid}</div>
      ${summary.with_note ? `<div class="summary-chip status-info">With GITEX Note: ${summary.with_note}</div>` : ""}
      ${summary.invalid ? `<div class="summary-chip status-danger">Invalid: ${summary.invalid}</div>` : ""}
      ${summary.duplicates ? `<div class="summary-chip status-warning">Duplicates (skipped): ${summary.duplicates}</div>` : ""}
      ${summary.missing_firstname ? `<div class="summary-chip status-warning">Missing First Name: ${summary.missing_firstname}</div>` : ""}
    `;
    $("batchCrispNotesBtn").classList.toggle("hidden", summary.with_note === 0);
    if ($("saveAllNotesBtn")) $("saveAllNotesBtn").classList.toggle("hidden", summary.with_note === 0);

    const query = ($("recipientSearchInput").value || "").trim().toLowerCase();
    const tbody = $("recipientsTableBody");
    tbody.innerHTML = "";

    state.rows.forEach((row, idx) => {
      if (query) {
        const hay = `${row.firstname} ${row.email} ${row.note || ""}`.toLowerCase();
        if (!hay.includes(query)) return;
      }

      const tr = document.createElement("tr");

      const allExtra = Object.entries(row.data || {}).filter(
        ([k]) => k !== state.emailColumn && k !== state.firstnameColumn && k !== state.noteColumn
      );
      const extraPairs = allExtra
        .slice(0, 3)
        .map(([k, v]) => `<span class="extra-tag">${escapeHtml(k)}: ${escapeHtml(v || "—")}</span>`)
        .join("");
      const moreTag = allExtra.length > 3 ? `<span class="extra-tag">+${allExtra.length - 3} more</span>` : "";

      let statusHtml = '<span class="status-pill status-success">Ready</span>';
      if (!row.valid) {
        const reason = row.warnings.filter((w) => w !== "Missing first name").join(", ") || "Invalid";
        statusHtml = `<span class="status-pill ${row.duplicate ? "status-warning" : "status-danger"}">${escapeHtml(reason)}</span>`;
      } else if (!row.firstname) {
        statusHtml = '<span class="status-pill status-warning">Ready (no name)</span>';
      }

      tr.innerHTML = `
        <td>${idx + 1}</td>
        <td><input class="cell-input fn-edit" type="text" value="${escapeHtml(row.firstname)}" placeholder="First name" /></td>
        <td><input class="cell-input email-edit" type="email" value="${escapeHtml(row.email)}" placeholder="email@domain.com" /></td>
        <td><input class="cell-input note-edit" type="text" value="${escapeHtml(row.note || "")}" placeholder="Optional GITEX note..." /></td>
        <td><div class="extra-tags">${extraPairs || '<span class="muted-sm">—</span>'}${moreTag}</div></td>
        <td>${statusHtml}</td>
        <td><button class="btn btn-ghost btn-sm remove-row-btn" type="button" title="Remove row">✕</button></td>
      `;

      tr.querySelector(".fn-edit").addEventListener("change", (e) => {
        row.firstname = e.target.value.trim();
        if (state.firstnameColumn && row.data && !isFullnameHeader(state.firstnameColumn)) {
          row.data[state.firstnameColumn] = row.firstname;
        }
        renderRecipientsUI();
        syncNoteBoxWithActiveRecipient();
        refreshPreview();
        persistRecipientsState();
      });

      tr.querySelector(".email-edit").addEventListener("change", (e) => {
        row.email = e.target.value.trim();
        if (state.emailColumn && row.data) row.data[state.emailColumn] = row.email;
        if (row.note) saveNoteForEmail(row.email, row.note);
        renderRecipientsUI();
        syncNoteBoxWithActiveRecipient();
        refreshPreview();
        persistRecipientsState();
      });

      tr.querySelector(".note-edit").addEventListener("change", (e) => {
        row.note = e.target.value.trim();
        if (state.noteColumn && row.data) row.data[state.noteColumn] = row.note;
        saveNoteForEmail(row.email, row.note);
        if (idx === state.previewIndex) syncNoteBoxWithActiveRecipient();
        renderRecipientsUI();
        refreshPreview();
        persistRecipientsState();
      });

      tr.querySelector(".remove-row-btn").addEventListener("click", () => {
        state.rows.splice(idx, 1);
        state.rows.forEach((r, i) => {
          r.row_index = i + 1;
        });
        if (state.previewIndex >= state.rows.length) {
          state.previewIndex = Math.max(0, state.rows.length - 1);
        }
        renderRecipientsUI();
        syncNoteBoxWithActiveRecipient();
        refreshPreview();
        persistRecipientsState();
      });

      tbody.appendChild(tr);
    });

    populatePreviewSelector();

    if (summary.valid > 0) {
      $("sendCampaignBtn").disabled = false;
      $("previewAllStep3Btn").disabled = false;
      $("sendCampaignBtn").textContent = `Send to ${summary.valid} Recipient${summary.valid === 1 ? "" : "s"}`;
      $("launchSummaryText").textContent = `Ready to send personalized emails to ${summary.valid} valid recipient${summary.valid === 1 ? "" : "s"} from ${$("fromEmailInput").value || "virtualizinghumans.ai"}.`;
    } else {
      $("sendCampaignBtn").disabled = true;
      $("previewAllStep3Btn").disabled = true;
      $("sendCampaignBtn").textContent = "Send Emails Now";
      $("launchSummaryText").textContent = "No valid recipients ready to send. Check your CSV emails.";
    }
  }

  function populatePreviewSelector() {
    const sel = $("previewRecipientSelect");
    sel.innerHTML = "";
    if (!state.rows.length) {
      sel.add(new Option("Sample: Nandini (nandini@example.com)", "0"));
      $("prevRecipientBtn").disabled = true;
      $("nextRecipientBtn").disabled = true;
      return;
    }

    state.rows.forEach((r, idx) => {
      const label = `${idx + 1}/${state.rows.length} — ${r.firstname || "(no name)"} (${r.email || "no email"})`;
      sel.add(new Option(label, String(idx), false, idx === state.previewIndex));
    });
    $("prevRecipientBtn").disabled = state.previewIndex <= 0;
    $("nextRecipientBtn").disabled = state.previewIndex >= state.rows.length - 1;
  }

  function getActivePreviewRecipient() {
    if (!state.rows.length) {
      return {
        email: "nandini@example.com",
        firstname: "Nandini",
        note: state.sampleLeadNote,
        data: { firstname: "Nandini", email: "nandini@example.com", company: "Example Corp", notes: state.sampleLeadNote },
      };
    }
    return state.rows[state.previewIndex] || state.rows[0];
  }

  function syncNoteBoxWithActiveRecipient() {
    const rec = getActivePreviewRecipient();
    const label = $("noteBoxLabel");
    const box = $("recipientNoteInput");
    if (!box || !label) return;
    const who = rec.firstname ? `${rec.firstname} (${rec.email})` : rec.email || "Selected Recipient";
    label.textContent = `GITEX Dubai Note for ${who} (Optional)`;
    box.value = rec.note || "";
    $("crispNoteStatus").textContent = "";
    const infoEl = $("companyResearchInfo");
    if (infoEl) infoEl.classList.add("hidden");
  }

  function getNoteSurroundingContext() {
    const tmp = document.createElement("div");
    tmp.innerHTML = getEditorHtml().replace(/<\/(p|div|br|li)>/gi, "\n");
    const plain = (tmp.textContent || "").replace(/\n{3,}/g, "\n\n").trim();
    const match = plain.match(/\{\{\s*notes?\s*\}\}/i);
    if (!match || match.index === undefined) {
      return { preceding_context: plain.slice(0, 450), following_context: "" };
    }
    const before = plain.slice(0, match.index).trim();
    const after = plain.slice(match.index + match[0].length).trim();
    return {
      preceding_context: before.slice(-450),
      following_context: after.slice(0, 600),
    };
  }

  async function handleCrispSingleNote() {
    const rawNote = $("recipientNoteInput").value.trim();
    const statusEl = $("crispNoteStatus");
    const infoEl = $("companyResearchInfo");

    const rec = getActivePreviewRecipient();
    const company = getRecipientCompany(rec);
    const includeAddon = $("includeCompanyAddonCheckbox") ? $("includeCompanyAddonCheckbox").checked : true;
    const { preceding_context, following_context } = getNoteSurroundingContext();
    $("crispNoteBtn").disabled = true;
    statusEl.textContent = !rawNote
      ? "Researching company & drafting contextual note..."
      : includeAddon
      ? "Researching company & crisping note..."
      : "Crisping with AI...";

    try {
      const resp = await fetch("/api/ai/crisp-note", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          raw_note: rawNote,
          firstname: rec.firstname || "",
          company,
          email: rec.email || "",
          event_name: "GITEX Summit in Dubai",
          include_company_addon: includeAddon,
          preceding_context,
          following_context,
          allow_blank_research: true,
          ai_overrides: getAiOverridesPayload(),
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "AI crisping failed");

      const crisped = data.crisped_note || "";
      $("recipientNoteInput").value = crisped;
      if (state.rows.length) {
        const activeRow = state.rows[state.previewIndex];
        activeRow.note = crisped;
        if (state.noteColumn && activeRow.data) activeRow.data[state.noteColumn] = crisped;
        saveNoteForEmail(activeRow.email, crisped);
        renderRecipientsUI();
        persistRecipientsState();
      } else {
        state.sampleLeadNote = crisped;
        saveNoteForEmail(rec.email, crisped);
      }

      if (infoEl) {
        const cr = data.company_research;
        if (includeAddon && cr && cr.summary) {
          infoEl.textContent = `Company insight (${cr.company || cr.domain}): ${cr.summary}`;
          infoEl.classList.remove("hidden");
        } else {
          infoEl.classList.add("hidden");
        }
      }
      if (data.needs_ai_key) {
        statusEl.innerHTML =
          'Formatted locally &amp; saved — <button type="button" class="link-like" id="openAiKeyLink" style="background:none;border:none;padding:0;font:inherit;cursor:pointer;">add Gemini or Vertex AI key</button> for full AI rewrite.';
        statusEl.className = "muted-sm";
        const lnk = $("openAiKeyLink");
        if (lnk) lnk.addEventListener("click", openSettingsModal);
      } else {
        statusEl.textContent = `✨ Enhanced via ${data.provider_used} & saved`;
        statusEl.className = "feedback-ok";
      }
      await refreshPreview();
    } catch (err) {
      statusEl.textContent = `AI error: ${err.message}`;
    } finally {
      $("crispNoteBtn").disabled = false;
    }
  }

  async function handleBatchCrispNotes() {
    const includeAddon = $("includeCompanyAddonCheckbox") ? $("includeCompanyAddonCheckbox").checked : true;
    const { preceding_context, following_context } = getNoteSurroundingContext();
    const items = state.rows
      .filter((r) => (r.note || "").trim())
      .map((r) => ({
        row_index: r.row_index,
        firstname: r.firstname || "",
        email: r.email || "",
        company: getRecipientCompany(r),
        note: r.note,
      }));
    if (!items.length) return;

    const btn = $("batchCrispNotesBtn");
    const fb = $("batchCrispFeedback");
    btn.disabled = true;
    fb.textContent = `Crisping ${items.length} conference note(s) with AI...`;
    fb.className = "feedback-line muted-sm";

    try {
      const resp = await fetch("/api/ai/crisp-notes-batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          items,
          event_name: "GITEX Summit in Dubai",
          include_company_addon: includeAddon,
          preceding_context,
          following_context,
          ai_overrides: getAiOverridesPayload(),
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Batch AI crisping failed");

      const byIndex = new Map((data.results || []).map((r) => [r.row_index, r.crisped_note]));
      const savedMap = loadSavedNotesMap();
      for (const row of state.rows) {
        if (byIndex.has(row.row_index)) {
          row.note = byIndex.get(row.row_index) || "";
          if (state.noteColumn && row.data) row.data[state.noteColumn] = row.note;
          const key = String(row.email || "").trim().toLowerCase();
          if (key && row.note.trim()) savedMap[key] = row.note.trim();
        }
      }
      saveSavedNotesMap(savedMap);
      renderRecipientsUI();
      syncNoteBoxWithActiveRecipient();
      persistRecipientsState();
      await refreshPreview();
      if (data.provider_used === "local_fallback") {
        fb.textContent = `Formatted & saved ${data.crisped_count} note(s) locally (add a Gemini or Vertex AI key in Mail Settings for full LLM rewriting).`;
        fb.className = "feedback-line muted-sm";
      } else {
        fb.textContent = `✨ Enhanced & saved ${data.crisped_count} note(s) via ${data.provider_used}!`;
        fb.className = "feedback-line feedback-ok";
      }
    } catch (err) {
      fb.textContent = `AI error: ${err.message}`;
      fb.className = "feedback-line feedback-err";
    } finally {
      btn.disabled = false;
    }
  }

  function isVaryGreetingEnabled() {
    const el = $("varyGreetingCheckbox");
    return el ? Boolean(el.checked) : true;
  }

  async function refreshPreview() {
    const recipient = getActivePreviewRecipient();
    const fromName = $("fromNameInput").value.trim();
    const fromEmail = $("fromEmailInput").value.trim();
    const subjectTemplate = $("subjectInput").value;
    const htmlTemplate = getEditorHtml();

    $("previewFrom").textContent = fromName ? `${fromName} <${fromEmail}>` : fromEmail;
    $("previewTo").textContent = recipient.email || "(missing email)";

    try {
      const resp = await fetch("/api/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          subject_template: subjectTemplate,
          html_template: htmlTemplate,
          recipient,
          vary_greeting: isVaryGreetingEnabled(),
        }),
      });
      const data = await resp.json();
      $("previewSubject").textContent = data.subject || "(no subject)";
      $("previewBody").innerHTML = data.html || "";

      const warnBox = $("previewWarningBanner");
      if (data.missing_placeholders && data.missing_placeholders.length > 0) {
        warnBox.textContent = `Blank placeholder for this recipient: {{${data.missing_placeholders.join("}}, {{")}}}. Fill it in Step 1 or use a fallback like {{firstname|there}}.`;
        warnBox.classList.remove("hidden");
      } else {
        warnBox.classList.add("hidden");
      }
    } catch {
      // ignore transient errors while typing
    }
  }

  // CSV upload handlers
  async function uploadCsvFile(file) {
    const formData = new FormData();
    formData.append("file", file);
    try {
      const resp = await fetch("/api/parse-csv", { method: "POST", body: formData });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Failed to parse CSV");
      const replace = Boolean($("replaceExistingCsvCheckbox") && $("replaceExistingCsvCheckbox").checked);
      applyCsvPayload(data, { replace });
    } catch (err) {
      alert(`CSV Error: ${err.message}`);
    }
  }

  async function importCsvText(csvText, options = {}) {
    try {
      const resp = await fetch("/api/parse-csv-text", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ csv_text: csvText }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Failed to parse CSV");
      const replace = options.replace !== undefined
        ? Boolean(options.replace)
        : Boolean($("replaceExistingCsvCheckbox") && $("replaceExistingCsvCheckbox").checked);
      applyCsvPayload(data, { replace });
    } catch (err) {
      alert(`CSV Error: ${err.message}`);
    }
  }

  // Editor toolbar & merge tags
  function insertTagIntoEditor(tag) {
    const token = `{{${tag}}}`;
    if (state.htmlMode) {
      const ta = $("htmlSourceEditor");
      const start = ta.selectionStart ?? ta.value.length;
      const end = ta.selectionEnd ?? ta.value.length;
      ta.value = ta.value.slice(0, start) + token + ta.value.slice(end);
      ta.focus();
      ta.selectionStart = ta.selectionEnd = start + token.length;
    } else {
      const editor = $("richEditor");
      editor.focus();
      const sel = window.getSelection();
      if (sel && sel.rangeCount > 0 && editor.contains(sel.anchorNode)) {
        const range = sel.getRangeAt(0);
        range.deleteContents();
        const node = document.createTextNode(token);
        range.insertNode(node);
        range.setStartAfter(node);
        range.collapse(true);
        sel.removeAllRanges();
        sel.addRange(range);
      } else {
        editor.innerHTML += token;
      }
    }
    refreshPreview();
  }

  function setupEditor() {
    document.querySelectorAll(".tb-btn[data-cmd]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (state.htmlMode) return;
        $("richEditor").focus();
        document.execCommand(btn.dataset.cmd, false, null);
        refreshPreview();
      });
    });

    $("insertLinkBtn").addEventListener("click", () => {
      if (state.htmlMode) return;
      const url = prompt("Enter URL (e.g. https://virtualizinghumans.ai):", "https://virtualizinghumans.ai");
      if (!url) return;
      $("richEditor").focus();
      document.execCommand("createLink", false, url);
      refreshPreview();
    });

    $("toggleHtmlSourceBtn").addEventListener("click", () => {
      state.htmlMode = !state.htmlMode;
      const rich = $("richEditor");
      const src = $("htmlSourceEditor");
      const btn = $("toggleHtmlSourceBtn");

      if (state.htmlMode) {
        src.value = rich.innerHTML;
        rich.classList.add("hidden");
        src.classList.remove("hidden");
        btn.classList.add("active");
      } else {
        rich.innerHTML = src.value;
        src.classList.add("hidden");
        rich.classList.remove("hidden");
        btn.classList.remove("active");
      }
      refreshPreview();
    });

    $("insertSubjectVarBtn").addEventListener("click", () => {
      const input = $("subjectInput");
      const token = "{{firstname}}";
      const start = input.selectionStart ?? input.value.length;
      const end = input.selectionEnd ?? input.value.length;
      input.value = input.value.slice(0, start) + token + input.value.slice(end);
      input.focus();
      input.selectionStart = input.selectionEnd = start + token.length;
      refreshPreview();
    });

    let previewDebounce = null;
    const schedulePreview = () => {
      clearTimeout(previewDebounce);
      previewDebounce = setTimeout(refreshPreview, 120);
    };

    if ($("presetDraft2Btn")) {
      $("presetDraft2Btn").addEventListener("click", () => applyTemplatePreset(DRAFT_2_TEMPLATE));
    }
    if ($("presetDraft1Btn")) {
      $("presetDraft1Btn").addEventListener("click", () => applyTemplatePreset(DRAFT_1_TEMPLATE));
    }
    if ($("presetWarmupBtn")) {
      $("presetWarmupBtn").addEventListener("click", () => applyTemplatePreset(WARMUP_TEMPLATE));
    }

    ["fromNameInput", "fromEmailInput", "replyToInput", "subjectInput"].forEach((id) => {
      $(id).addEventListener("input", () => {
        updateDeliverabilityHint();
        schedulePreview();
        if (id === "fromEmailInput" && state.rows.length) {
          const validCount = state.rows.filter((r) => r.valid).length;
          $("launchSummaryText").textContent = `Ready to send personalized emails to ${validCount} valid recipient${validCount === 1 ? "" : "s"} from ${$("fromEmailInput").value || "virtualizinghumans.ai"}.`;
        }
      });
    });

    $("richEditor").addEventListener("input", () => {
      updateDeliverabilityHint();
      schedulePreview();
    });
    $("htmlSourceEditor").addEventListener("input", () => {
      updateDeliverabilityHint();
      schedulePreview();
    });
    if ($("varyGreetingCheckbox")) {
      $("varyGreetingCheckbox").addEventListener("change", refreshPreview);
    }

    if ($("addAttachmentBtn") && $("attachmentsInput")) {
      $("addAttachmentBtn").addEventListener("click", () => $("attachmentsInput").click());
      $("attachmentsInput").addEventListener("change", async (e) => {
        if (e.target.files && e.target.files.length) {
          await handleAttachmentFiles(e.target.files);
          e.target.value = "";
        }
      });
    }
    const attDrop = $("attachmentsDropZone");
    if (attDrop) {
      attDrop.addEventListener("dragover", (e) => {
        e.preventDefault();
        attDrop.classList.add("drag-over");
      });
      attDrop.addEventListener("dragleave", () => attDrop.classList.remove("drag-over"));
      attDrop.addEventListener("drop", async (e) => {
        e.preventDefault();
        attDrop.classList.remove("drag-over");
        if (e.dataTransfer.files && e.dataTransfer.files.length) {
          await handleAttachmentFiles(e.dataTransfer.files);
        }
      });
    }
  }

  // Test email
  async function handleSendTest() {
    const testEmail = $("testEmailInput").value.trim();
    const feedback = $("testSendResult");
    if (!testEmail || !isValidEmail(testEmail)) {
      feedback.textContent = "Please enter a valid test email address.";
      feedback.className = "feedback-line feedback-err";
      return;
    }

    $("sendTestBtn").disabled = true;
    feedback.textContent = "Sending test email...";
    feedback.className = "feedback-line muted-sm";

    try {
      const resp = await fetch("/api/send-test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          test_to_email: testEmail,
          from_name: $("fromNameInput").value.trim(),
          from_email: $("fromEmailInput").value.trim(),
          reply_to: $("replyToInput").value.trim(),
          subject_template: $("subjectInput").value,
          html_template: getEditorHtml(),
          sample_recipient: getActivePreviewRecipient(),
          vary_greeting: isVaryGreetingEnabled(),
          attachments: getAttachmentsPayload(),
          provider_overrides: getProviderOverridesPayload(),
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Failed to send test email");

      const modeNote =
        effectiveProvider() === "dry_run"
          ? " (Dry Run simulated)"
          : data.result && data.result.saved_to_sent
          ? " (Saved to Sent folder)"
          : "";
      feedback.textContent = `Test email sent to ${testEmail}${modeNote}!`;
      feedback.className = "feedback-line feedback-ok";
    } catch (err) {
      feedback.textContent = `Failed: ${err.message}`;
      feedback.className = "feedback-line feedback-err";
    } finally {
      $("sendTestBtn").disabled = false;
    }
  }

  // Campaign launch & polling
  function openConfirmModal() {
    const sendable = state.rows.filter((r) => r.valid);
    if (!sendable.length) {
      alert("Please upload a CSV with at least 1 valid recipient.");
      return;
    }
    const fromEmail = $("fromEmailInput").value.trim();
    const subject = $("subjectInput").value.trim();
    if (!fromEmail || !isValidEmail(fromEmail)) {
      alert("Please enter a valid Sender Email address.");
      return;
    }
    if (!subject) {
      alert("Please enter an email subject.");
      return;
    }

    const batchLimitVal = $("batchLimitSelect") && $("batchLimitSelect").value ? Number($("batchLimitSelect").value) : null;
    const targetCount = batchLimitVal ? Math.min(batchLimitVal, sendable.length) : sendable.length;
    const warmupPacing = $("warmupPacingCheckbox") ? $("warmupPacingCheckbox").checked : false;

    $("confirmModalBody").textContent =
      `You are about to send personalized emails to ${targetCount} recipient${targetCount === 1 ? "" : "s"}${batchLimitVal && sendable.length > batchLimitVal ? ` (warm-up batch of ${sendable.length})` : ""}.`;
    $("confirmModalDetails").innerHTML = `
      <div><strong>From:</strong> ${escapeHtml($("fromNameInput").value)} &lt;${escapeHtml(fromEmail)}&gt;</div>
      <div><strong>Subject:</strong> ${escapeHtml(subject)}</div>
      <div><strong>Provider:</strong> ${escapeHtml(effectiveProvider().toUpperCase())}</div>
      <div><strong>Recipients:</strong> ${targetCount} to send now${batchLimitVal && sendable.length > batchLimitVal ? ` (${sendable.length - targetCount} deferred for next warm-up batch)` : ""} (${state.rows.length - sendable.length} invalid/duplicate skipped)</div>
      <div><strong>Warm-Up Pacing:</strong> ${warmupPacing ? "On (5–8s organic spacing + pause every 10)" : `Standard (${Number($("delaySecondsInput").value || 0.5)}s)`}</div>
      ${state.attachments.length ? `<div><strong>Attachments:</strong> ${state.attachments.map((a) => escapeHtml(a.filename)).join(", ")}</div>` : ""}
    `;
    $("confirmModal").classList.remove("hidden");
  }

  async function launchCampaign() {
    $("confirmModal").classList.add("hidden");
    const sendable = state.rows.filter((r) => r.valid);
    const batchLimitVal = $("batchLimitSelect") && $("batchLimitSelect").value ? Number($("batchLimitSelect").value) : null;
    const warmupPacing = $("warmupPacingCheckbox") ? $("warmupPacingCheckbox").checked : false;

    $("sendCampaignBtn").disabled = true;
    $("campaignProgressArea").classList.remove("hidden");

    try {
      const resp = await fetch("/api/campaigns", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          from_name: $("fromNameInput").value.trim(),
          from_email: $("fromEmailInput").value.trim(),
          reply_to: $("replyToInput").value.trim(),
          subject_template: $("subjectInput").value,
          html_template: getEditorHtml(),
          recipients: sendable.map((r) => ({
            row_index: r.row_index,
            email: r.email,
            firstname: r.firstname,
            note: r.note || "",
            data: r.data || {},
          })),
          delay_seconds: Number($("delaySecondsInput").value || 0.5),
          vary_greeting: isVaryGreetingEnabled(),
          warmup_pacing: warmupPacing,
          batch_limit: batchLimitVal,
          attachments: getAttachmentsPayload(),
          provider_overrides: getProviderOverridesPayload(),
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Could not start campaign");

      state.activeCampaignId = data.id;
      renderCampaignProgress(data);
      startPollingCampaign(data.id);
    } catch (err) {
      alert(`Cannot start campaign: ${err.message}`);
      $("sendCampaignBtn").disabled = false;
    }
  }

  function startPollingCampaign(campaignId) {
    clearInterval(state.pollTimer);
    state.pollTimer = setInterval(async () => {
      try {
        const resp = await fetch(`/api/campaigns/${campaignId}`);
        if (!resp.ok) return;
        const data = await resp.json();
        renderCampaignProgress(data);
        if (!["queued", "sending"].includes(data.status)) {
          clearInterval(state.pollTimer);
          $("sendCampaignBtn").disabled = false;
        }
      } catch {
        // retry on next tick
      }
    }, 900);
  }

  function renderCampaignProgress(c) {
    const counts = c.counts || { total: 0, sent: 0, failed: 0, skipped: 0, pending: 0 };
    const done = counts.sent + counts.failed + counts.skipped;
    const pct = counts.total ? Math.round((done / counts.total) * 100) : 0;

    $("progressBarFill").style.width = `${pct}%`;

    const badge = $("campaignStatusBadge");
    const statusLabels = {
      queued: ["Queued", "status-info"],
      sending: [`Sending (${done}/${counts.total})...`, "status-info"],
      completed: ["Completed", "status-success"],
      completed_with_errors: ["Completed with Errors", "status-warning"],
      cancelled: ["Cancelled", "status-warning"],
      failed: ["Failed", "status-danger"],
    };
    const [label, cls] = statusLabels[c.status] || [c.status, "status-neutral"];
    badge.textContent = label;
    badge.className = `status-pill ${cls}`;

    $("campaignMetaText").textContent = ` Campaign ${c.id} · Provider: ${c.provider.toUpperCase()}`;

    const isActive = c.status === "queued" || c.status === "sending";
    $("cancelCampaignBtn").classList.toggle("hidden", !isActive);
    const dlBtn = $("downloadReportBtn");
    dlBtn.classList.toggle("hidden", isActive);
    dlBtn.href = `/api/campaigns/${c.id}/report`;

    const remBtn = $("downloadRemainingBtn");
    if (remBtn) {
      const hasRemaining = !isActive && (counts.skipped > 0 || counts.failed > 0);
      remBtn.classList.toggle("hidden", !hasRemaining);
      remBtn.href = `/api/campaigns/${c.id}/remaining-csv`;
    }

    $("campaignCountsStrip").innerHTML = `
      <div class="summary-chip status-success">Sent: ${counts.sent}</div>
      <div class="summary-chip status-danger">Failed: ${counts.failed}</div>
      <div class="summary-chip">Pending: ${counts.pending}</div>
      ${counts.skipped ? `<div class="summary-chip status-warning">Skipped: ${counts.skipped}</div>` : ""}
    `;

    const tbody = $("campaignResultsBody");
    tbody.innerHTML = "";
    for (const r of c.recipients || []) {
      const tr = document.createElement("tr");
      const badgeCls =
        r.status === "sent"
          ? "status-success"
          : r.status === "failed"
          ? "status-danger"
          : r.status === "skipped"
          ? "status-warning"
          : "status-neutral";
      const details = r.error
        ? escapeHtml(r.error)
        : r.sent_at
        ? r.sent_folder_saved
          ? "Delivered (Saved to Sent)"
          : "Delivered"
        : "Waiting";
      tr.innerHTML = `
        <td>${r.row_index}</td>
        <td>${escapeHtml(r.firstname || "—")}</td>
        <td>${escapeHtml(r.email)}</td>
        <td><span class="status-pill ${badgeCls}">${escapeHtml(r.status)}</span></td>
        <td class="muted-sm">${details}</td>
      `;
      tbody.appendChild(tr);
    }
  }

  let allPreviewsCache = null;
  let previewAllFilter = "all";

  function renderPreviewAllList() {
    const listEl = $("previewAllList");
    if (!allPreviewsCache) return;

    const query = ($("previewAllSearchInput").value || "").trim().toLowerCase();
    const fromName = $("fromNameInput").value.trim();
    const fromEmail = $("fromEmailInput").value.trim();
    const fromLine = fromName ? `${fromName} <${fromEmail}>` : fromEmail;

    const filtered = (allPreviewsCache.previews || []).filter((p) => {
      if (previewAllFilter === "with_note" && !p.has_note) return false;
      if (previewAllFilter === "without_note" && p.has_note) return false;
      if (query) {
        const hay = `${p.firstname} ${p.email} ${p.note} ${p.subject} ${p.text}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });

    if (!filtered.length) {
      listEl.innerHTML = '<div class="muted" style="padding: 18px; text-align: center;">No matching emails for this filter.</div>';
      return;
    }

    listEl.innerHTML = "";
    filtered.forEach((item) => {
      const card = document.createElement("div");
      card.className = "preview-all-card";

      const badge = item.has_note
        ? '<span class="status-pill status-info">With GITEX Note</span>'
        : '<span class="status-pill status-neutral">Without Note</span>';

      const noteStrip = item.has_note
        ? `<div class="preview-all-card-note"><strong>Note:</strong> ${escapeHtml(item.note)}</div>`
        : "";

      card.innerHTML = `
        <div class="preview-all-card-head">
          <div>
            <strong>#${item.row_index} · ${escapeHtml(item.firstname || "(no name)")}</strong>
            <span class="muted-sm">&lt;${escapeHtml(item.email)}&gt;</span>
          </div>
          <div style="display:flex; align-items:center; gap:8px;">
            ${badge}
            <button type="button" class="btn btn-ghost btn-sm jump-edit-btn">Edit Note</button>
          </div>
        </div>
        ${noteStrip}
        <div class="preview-all-card-meta">
          <div><span class="meta-k">From:</span> ${escapeHtml(fromLine)}</div>
          <div><span class="meta-k">Subject:</span> <strong>${escapeHtml(item.subject)}</strong></div>
        </div>
        <div class="preview-all-card-body">${item.html}</div>
      `;

      card.querySelector(".jump-edit-btn").addEventListener("click", () => {
        const idx = state.rows.findIndex((r) => r.row_index === item.row_index && r.email === item.email);
        if (idx >= 0) {
          state.previewIndex = idx;
          populatePreviewSelector();
          syncNoteBoxWithActiveRecipient();
          refreshPreview();
        }
        $("previewAllModal").classList.add("hidden");
        $("recipientNoteInput").focus();
      });

      listEl.appendChild(card);
    });
  }

  async function openPreviewAllModal() {
    const sendable = state.rows.filter((r) => r.valid);
    const targetList = sendable.length ? sendable : [getActivePreviewRecipient()];

    $("previewAllModal").classList.remove("hidden");
    $("previewAllList").innerHTML = '<div class="muted" style="padding: 18px;">Rendering all personalized emails...</div>';

    try {
      const resp = await fetch("/api/preview-all", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          subject_template: $("subjectInput").value,
          html_template: getEditorHtml(),
          recipients: targetList.map((r, i) => ({
            row_index: r.row_index || i + 1,
            email: r.email,
            firstname: r.firstname,
            note: r.note || "",
            data: r.data || {},
          })),
          vary_greeting: isVaryGreetingEnabled(),
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Could not render previews");

      allPreviewsCache = data;
      previewAllFilter = "all";
      document.querySelectorAll(".filter-tab").forEach((b) => b.classList.toggle("active", b.dataset.filter === "all"));

      $("previewAllSubtitle").textContent =
        `Showing all ${data.total} email(s): ${data.with_note} with GITEX Dubai notes, ${data.without_note} without notes.`;
      $("filterTabAll").textContent = `All (${data.total})`;
      $("filterTabWithNote").textContent = `With GITEX Note (${data.with_note})`;
      $("filterTabWithoutNote").textContent = `Without Note (${data.without_note})`;
      $("previewAllSearchInput").value = "";
      $("sendFromPreviewAllBtn").disabled = sendable.length === 0;
      $("sendFromPreviewAllBtn").textContent = sendable.length
        ? `Send to ${sendable.length} Recipient${sendable.length === 1 ? "" : "s"}`
        : "Upload CSV to Send";

      renderPreviewAllList();
    } catch (err) {
      $("previewAllList").innerHTML = `<div class="feedback-err" style="padding: 18px;">Error: ${escapeHtml(err.message)}</div>`;
    }
  }

  // Settings Modal
  function syncProviderFieldsVisibility() {
    const val = $("providerSelect").value;
    $("smtpSettingsFields").classList.toggle("hidden", val !== "smtp");
    $("resendSettingsFields").classList.toggle("hidden", val !== "resend");
    $("sendgridSettingsFields").classList.toggle("hidden", val !== "sendgrid");

    const aiVal = $("aiProviderSelect").value;
    $("geminiAiFields").classList.toggle("hidden", aiVal !== "gemini" && aiVal !== "auto");
    $("vertexAiFields").classList.toggle("hidden", aiVal !== "vertex" && aiVal !== "auto");
    $("openaiAiFields").classList.toggle("hidden", aiVal !== "openai");
  }

  function openSettingsModal() {
    const ps = state.providerSettings;
    const ai = state.aiSettings;
    const cfg = state.serverConfig || {};
    $("providerSelect").value = effectiveProvider();
    $("smtpHostInput").value = ps.smtp_host || cfg.smtp_host || "";
    $("smtpPortInput").value = ps.smtp_port || cfg.smtp_port || 465;
    $("smtpUserInput").value = ps.smtp_username || cfg.smtp_username || "";
    $("smtpPassInput").value = ps.smtp_password || "";
    $("smtpTlsCheckbox").checked = typeof ps.smtp_use_tls === "boolean" ? ps.smtp_use_tls : Boolean(cfg.smtp_use_tls);
    $("smtpSslCheckbox").checked = typeof ps.smtp_use_ssl === "boolean" ? ps.smtp_use_ssl : (cfg.smtp_use_ssl ?? true);
    $("resendKeyInput").value = ps.resend_api_key || "";
    $("sendgridKeyInput").value = ps.sendgrid_api_key || "";

    $("aiProviderSelect").value = ai.ai_provider || "auto";
    $("geminiKeyInput").value = ai.gemini_api_key || "";
    $("geminiModelInput").value = ai.gemini_model || "gemini-3.5-flash-lite";
    $("vertexProjectInput").value = ai.vertex_project_id || "";
    $("vertexLocationInput").value = ai.vertex_location || "us-central1";
    $("vertexApiKeyInput").value = ai.vertex_api_key || "";
    $("vertexModelInput").value = ai.vertex_model || "gemini-3.5-flash-lite";
    $("openaiKeyInput").value = ai.openai_api_key || "";

    $("settingsTestFeedback").textContent = "";
    syncProviderFieldsVisibility();
    $("settingsModal").classList.remove("hidden");
  }

  function readSettingsFormIntoState() {
    state.providerSettings.provider = $("providerSelect").value;
    state.providerSettings.smtp_host = $("smtpHostInput").value.trim();
    state.providerSettings.smtp_port = $("smtpPortInput").value.trim();
    state.providerSettings.smtp_username = $("smtpUserInput").value.trim();
    state.providerSettings.smtp_password = $("smtpPassInput").value;
    state.providerSettings.smtp_use_tls = $("smtpTlsCheckbox").checked;
    state.providerSettings.smtp_use_ssl = $("smtpSslCheckbox").checked;
    state.providerSettings.resend_api_key = $("resendKeyInput").value.trim();
    state.providerSettings.sendgrid_api_key = $("sendgridKeyInput").value.trim();

    state.aiSettings.ai_provider = $("aiProviderSelect").value;
    state.aiSettings.gemini_api_key = $("geminiKeyInput").value.trim();
    state.aiSettings.gemini_model = $("geminiModelInput").value.trim() || "gemini-3.5-flash-lite";
    state.aiSettings.vertex_project_id = $("vertexProjectInput").value.trim();
    state.aiSettings.vertex_location = $("vertexLocationInput").value.trim() || "us-central1";
    state.aiSettings.vertex_api_key = $("vertexApiKeyInput").value.trim();
    state.aiSettings.vertex_model = $("vertexModelInput").value.trim() || "gemini-3.5-flash-lite";
    state.aiSettings.openai_api_key = $("openaiKeyInput").value.trim();
  }

  async function testProviderConnection() {
    readSettingsFormIntoState();
    const fb = $("settingsTestFeedback");
    fb.textContent = "Testing connection...";
    fb.className = "feedback-line muted-sm";
    try {
      const resp = await fetch("/api/test-connection", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(getProviderOverridesPayload()),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Connection failed");
      fb.textContent = data.message || "Connection verified!";
      fb.className = "feedback-line feedback-ok";
    } catch (err) {
      fb.textContent = `Error: ${err.message}`;
      fb.className = "feedback-line feedback-err";
    }
  }

  // Event wiring
  function bindEvents() {
    const dropZone = $("dropZone");
    const fileInput = $("csvFileInput");

    $("uploadCsvBtn").addEventListener("click", () => fileInput.click());
    dropZone.addEventListener("click", () => fileInput.click());
    dropZone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        fileInput.click();
      }
    });

    fileInput.addEventListener("change", () => {
      if (fileInput.files && fileInput.files[0]) {
        uploadCsvFile(fileInput.files[0]);
        fileInput.value = "";
      }
    });

    dropZone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropZone.classList.add("drag-over");
    });
    dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
    dropZone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropZone.classList.remove("drag-over");
      const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (file) uploadCsvFile(file);
    });

    $("togglePasteCsvBtn").addEventListener("click", () => {
      updatePasteHeaderHint();
      $("pasteCsvBox").classList.toggle("hidden");
    });
    $("cancelPasteCsvBtn").addEventListener("click", () => {
      $("pasteCsvBox").classList.add("hidden");
    });
    $("parsePastedCsvBtn").addEventListener("click", () => {
      const txt = $("pasteCsvTextarea").value.trim();
      if (!txt) return alert("Please paste CSV rows first.");
      const firstLine = txt.split(/\r?\n/, 1)[0] || "";
      const firstCells = firstLine.split(/[,\t;]/).map((c) => c.trim().toLowerCase());
      const alreadyHasHeader = !firstLine.includes("@") && firstCells.some((c) => c.includes("email") || c.includes("first"));
      const emailInFirstCol = (firstCells[0] || "").includes("@");
      const payloadText =
        alreadyHasHeader || emailInFirstCol
          ? txt
          : `${$("pasteFixedHeader").textContent.trim()}\n${txt}`;
      importCsvText(payloadText);
      $("pasteCsvTextarea").value = "";
      $("pasteCsvBox").classList.add("hidden");
    });

    if ($("addRowBtn")) {
      $("addRowBtn").addEventListener("click", () => {
        if (!state.headers.length) {
          state.headers = ["firstname", "email", "company", "notes"];
          state.firstnameColumn = "firstname";
          state.emailColumn = "email";
          state.noteColumn = "notes";
        }
        const emptyData = {};
        for (const h of state.headers) emptyData[h] = "";
        state.rows.push({
          row_index: state.rows.length + 1,
          firstname: "",
          email: "",
          note: "",
          data: emptyData,
        });
        state.previewIndex = state.rows.length - 1;
        updatePasteHeaderHint();
        populateColumnSelectors();
        renderMergeTagChips();
        renderRecipientsUI();
        syncNoteBoxWithActiveRecipient();
        refreshPreview();
        persistRecipientsState();
        const inputs = document.querySelectorAll("#recipientsTableBody .fn-edit");
        if (inputs.length) inputs[inputs.length - 1].focus();
      });
    }

    if ($("clearListBtn")) {
      $("clearListBtn").addEventListener("click", () => {
        if (!confirm("Clear all recipients from the current table? (Your saved per-email AI notes remain stored unless cleared separately.)")) {
          return;
        }
        state.headers = [];
        state.emailColumn = null;
        state.firstnameColumn = null;
        state.noteColumn = "";
        state.rows = [];
        state.previewIndex = 0;
        if ($("batchCrispFeedback")) $("batchCrispFeedback").textContent = "";
        updatePasteHeaderHint();
        renderMergeTagChips();
        renderRecipientsUI();
        syncNoteBoxWithActiveRecipient();
        refreshPreview();
        persistRecipientsState();
      });
    }

    $("loadSampleBtn").addEventListener("click", () => {
      importCsvText(
        "firstname,email,company,notes\n" +
          'Nandini,nandini@example.com,Apex Robotics,"Met at GITEX Dubai booth, loved our digital human avatar demo for customer onboarding, asked about Arabic and English support plus pilot pricing."\n' +
          'Arjun,arjun@example.com,Nova Labs,"Quick chat after the AI panel at GITEX Global Dubai; interested in enterprise SDK integration timelines."\n' +
          "Priya,priya@example.com,Vertex AI,\n" +
          'Rohan,rohan@example.com,CloudScale,"Discussed deploying interactive virtual assistants across retail kiosks in UAE; wants a 15 min follow-up call."\n' +
          "Meera,meera@example.com,Synapse Systems,\n"
      );
    });

    $("emailColSelect").addEventListener("change", remapColumns);
    $("firstnameColSelect").addEventListener("change", remapColumns);
    $("noteColSelect").addEventListener("change", remapColumns);
    $("recipientSearchInput").addEventListener("input", renderRecipientsUI);
    $("batchCrispNotesBtn").addEventListener("click", handleBatchCrispNotes);

    if ($("saveAllNotesBtn")) {
      $("saveAllNotesBtn").addEventListener("click", () => {
        const map = loadSavedNotesMap();
        let savedCount = 0;
        for (const row of state.rows) {
          const key = String(row.email || "").trim().toLowerCase();
          const note = String(row.note || "").trim();
          if (key && note) {
            map[key] = note;
            savedCount += 1;
          }
        }
        saveSavedNotesMap(map);
        persistRecipientsState();
        renderRecipientsUI();
        const fb = $("batchCrispFeedback");
        if (fb) {
          fb.textContent = `💾 Saved ${savedCount} note(s) to browser storage.`;
          fb.className = "feedback-line feedback-ok";
        }
      });
    }

    if ($("clearSavedNotesBtn")) {
      $("clearSavedNotesBtn").addEventListener("click", () => {
        if (!confirm("Clear all saved per-email AI notes from browser storage?")) return;
        localStorage.removeItem(NOTES_STORAGE_KEY);
        renderRecipientsUI();
        const fb = $("batchCrispFeedback");
        if (fb) {
          fb.textContent = "Cleared saved per-email AI notes.";
          fb.className = "feedback-line muted-sm";
        }
      });
    }

    $("prevRecipientBtn").addEventListener("click", () => {
      if (state.previewIndex > 0) {
        state.previewIndex -= 1;
        populatePreviewSelector();
        syncNoteBoxWithActiveRecipient();
        refreshPreview();
      }
    });
    $("nextRecipientBtn").addEventListener("click", () => {
      if (state.previewIndex < state.rows.length - 1) {
        state.previewIndex += 1;
        populatePreviewSelector();
        syncNoteBoxWithActiveRecipient();
        refreshPreview();
      }
    });
    $("previewRecipientSelect").addEventListener("change", (e) => {
      state.previewIndex = Number(e.target.value) || 0;
      populatePreviewSelector();
      syncNoteBoxWithActiveRecipient();
      refreshPreview();
    });

    $("recipientNoteInput").addEventListener("input", () => {
      const val = $("recipientNoteInput").value;
      if (state.rows.length) {
        const activeRow = state.rows[state.previewIndex];
        activeRow.note = val;
        if (state.noteColumn && activeRow.data) activeRow.data[state.noteColumn] = val;
        saveNoteForEmail(activeRow.email, val);
        persistRecipientsState();
      } else {
        state.sampleLeadNote = val;
      }
      refreshPreview();
    });
    $("crispNoteBtn").addEventListener("click", handleCrispSingleNote);
    if ($("saveSingleNoteBtn")) {
      $("saveSingleNoteBtn").addEventListener("click", () => {
        const rec = getActivePreviewRecipient();
        const val = $("recipientNoteInput").value.trim();
        if (!rec.email) {
          $("crispNoteStatus").textContent = "Add an email address for this row before saving.";
          return;
        }
        saveNoteForEmail(rec.email, val);
        persistRecipientsState();
        renderRecipientsUI();
        $("crispNoteStatus").textContent = val ? `💾 Saved note for ${rec.email}` : `Cleared saved note for ${rec.email}`;
        $("crispNoteStatus").className = val ? "feedback-ok" : "muted-sm";
      });
    }
    $("clearNoteBtn").addEventListener("click", () => {
      $("recipientNoteInput").value = "";
      if (state.rows.length) {
        const activeRow = state.rows[state.previewIndex];
        activeRow.note = "";
        if (state.noteColumn && activeRow.data) activeRow.data[state.noteColumn] = "";
        saveNoteForEmail(activeRow.email, "");
        renderRecipientsUI();
        persistRecipientsState();
      } else {
        state.sampleLeadNote = "";
      }
      refreshPreview();
    });

    $("sendTestBtn").addEventListener("click", handleSendTest);
    $("previewAllBtn").addEventListener("click", openPreviewAllModal);
    $("previewAllStep3Btn").addEventListener("click", openPreviewAllModal);
    $("closePreviewAllBtn").addEventListener("click", () => $("previewAllModal").classList.add("hidden"));
    $("closePreviewAllFooterBtn").addEventListener("click", () => $("previewAllModal").classList.add("hidden"));
    $("sendFromPreviewAllBtn").addEventListener("click", () => {
      $("previewAllModal").classList.add("hidden");
      openConfirmModal();
    });
    $("previewAllSearchInput").addEventListener("input", renderPreviewAllList);
    document.querySelectorAll(".filter-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        previewAllFilter = btn.dataset.filter || "all";
        document.querySelectorAll(".filter-tab").forEach((b) => b.classList.toggle("active", b === btn));
        renderPreviewAllList();
      });
    });

    $("sendCampaignBtn").addEventListener("click", openConfirmModal);
    $("cancelModalBtn").addEventListener("click", () => $("confirmModal").classList.add("hidden"));
    $("confirmSendBtn").addEventListener("click", launchCampaign);

    $("cancelCampaignBtn").addEventListener("click", async () => {
      if (!state.activeCampaignId) return;
      await fetch(`/api/campaigns/${state.activeCampaignId}/cancel`, { method: "POST" });
    });

    $("openSettingsBtn").addEventListener("click", openSettingsModal);
    $("closeSettingsBtn").addEventListener("click", () => $("settingsModal").classList.add("hidden"));
    $("closeSettingsFooterBtn").addEventListener("click", () => $("settingsModal").classList.add("hidden"));

    ["confirmModal", "settingsModal", "previewAllModal"].forEach((id) => {
      $(id).addEventListener("click", (e) => {
        if (e.target === $(id)) $(id).classList.add("hidden");
      });
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        ["confirmModal", "settingsModal", "previewAllModal"].forEach((id) => $(id).classList.add("hidden"));
      }
    });
    $("providerSelect").addEventListener("change", syncProviderFieldsVisibility);
    $("aiProviderSelect").addEventListener("change", syncProviderFieldsVisibility);
    $("testConnectionBtn").addEventListener("click", testProviderConnection);
    $("saveSettingsBtn").addEventListener("click", () => {
      readSettingsFormIntoState();
      persistSettings();
      updateProviderBadge();
      updateAiProviderBadge();
      $("settingsModal").classList.add("hidden");
    });
  }

  // Initialize
  loadStoredSettings();
  setupEditor();
  renderMergeTagChips();
  bindEvents();
  loadStoredRecipientsState();
  updateDeliverabilityHint();
  fetchServerConfig();
})();
