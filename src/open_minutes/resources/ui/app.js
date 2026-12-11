"use strict";

const $ = (id) => document.getElementById(id);
const state = { status: null, profile: null, view: null, meeting: null, stem: null, recording: null };
const KEY_STORE = "open-minutes-keys";

// ---------------------------------------------------------------- helpers

function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function toast(message, isError = false) {
  const el = $("toast");
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.add("hidden"), isError ? 7000 : 3000);
}

async function api(method, path, body, raw = false) {
  const options = { method, headers: { "X-Open-Minutes": "1" } };
  if (body instanceof Blob || typeof body === "string") {
    options.body = body;
  } else if (body !== undefined) {
    options.body = JSON.stringify(body);
    options.headers["Content-Type"] = "application/json";
  }
  const response = await fetch(path, options);
  if (raw) return response.text();
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || response.statusText);
  return data;
}

function fmtTime(seconds) {
  const s = Math.round(seconds);
  return [Math.floor(s / 3600), Math.floor((s % 3600) / 60), s % 60].map((n) => String(n).padStart(2, "0")).join(":");
}

function fmtSize(bytes) {
  return `${(bytes / 1048576).toFixed(1)} MB`;
}

function keys() {
  return { openai: $("key-openai").value.trim(), anthropic: $("key-anthropic").value.trim(), gemini: $("key-gemini").value.trim() };
}

function saveKeys() {
  sessionStorage.setItem(KEY_STORE, JSON.stringify(keys()));
}

function loadKeys() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY_STORE) || "{}");
    for (const p of ["openai", "anthropic", "gemini"]) $(`key-${p}`).value = saved[p] || "";
  } catch { /* ignore */ }
}

function profileUrl(suffix = "") {
  return `/api/profiles/${encodeURIComponent(state.profile)}${suffix}`;
}

function meetingUrl(suffix = "") {
  return profileUrl(`/meetings/${encodeURIComponent(state.stem)}${suffix}`);
}

async function pollJob(id, onDone) {
  const log = $("job-log");
  log.classList.remove("hidden");
  for (;;) {
    const job = await api("GET", `/api/jobs/${id}`);
    log.textContent = job.log.join("\n");
    log.scrollTop = log.scrollHeight;
    if (job.status === "done") return onDone(job.result);
    if (job.status === "error") throw new Error(job.error);
    await new Promise((r) => setTimeout(r, 1000));
  }
}

// ---------------------------------------------------------------- minimal Markdown

function inline(text) {
  let html = esc(text);
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/(^|[^*\w])\*([^*]+?)\*(?!\w)/g, "$1<em>$2</em>");
  html = html.replace(/\[TO BE CONFIRMED\]/g, '<span class="tbc">[TO BE CONFIRMED]</span>');
  return html;
}

function renderMarkdown(md) {
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let list = null;
  const closeList = () => { if (list) { out.push(`</${list}>`); list = null; } };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const t = line.trim();
    if (!t) { closeList(); continue; }
    const h = t.match(/^(#{1,6})\s+(.*)$/);
    if (h) { closeList(); out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); continue; }
    if (t.startsWith("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[i + 1])) {
      closeList();
      const cells = (row) => row.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
      out.push("<table><thead><tr>" + cells(t).map((c) => `<th>${inline(c)}</th>`).join("") + "</tr></thead><tbody>");
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        out.push("<tr>" + cells(lines[i]).map((c) => `<td>${inline(c)}</td>`).join("") + "</tr>");
        i++;
      }
      i--;
      out.push("</tbody></table>");
      continue;
    }
    const b = t.match(/^[-*+]\s+(.*)$/);
    const n = t.match(/^\d+[.)]\s+(.*)$/);
    if (b || n) {
      const kind = b ? "ul" : "ol";
      if (list !== kind) { closeList(); out.push(`<${kind}>`); list = kind; }
      out.push(`<li>${inline((b || n)[1])}</li>`);
      continue;
    }
    closeList();
    out.push(`<p>${inline(t)}</p>`);
  }
  closeList();
  return out.join("\n");
}

// ---------------------------------------------------------------- profiles

async function loadProfiles(select) {
  const names = await api("GET", "/api/profiles");
  const picker = $("profile-select");
  picker.innerHTML = names.map((n) => `<option>${esc(n)}</option>`).join("");
  $("empty").classList.toggle("hidden", names.length > 0);
  $("tabs").classList.toggle("hidden", names.length === 0);
  $("tab-meetings").classList.toggle("hidden", names.length === 0);
  if (!names.length) return;
  state.profile = select && names.includes(select) ? select : names[0];
  picker.value = state.profile;
  await loadProfile();
}

async function newProfile() {
  const name = prompt("Profile name (letters, digits, - _ .):");
  if (!name) return;
  try {
    await api("POST", "/api/profiles", { name });
    await loadProfiles(name);
    toast(`Created profile ${name}`);
  } catch (e) { toast(e.message, true); }
}

async function loadProfile() {
  const view = await api("GET", profileUrl());
  state.view = view;
  $("rec-folder").textContent = `${view.root}/recordings`;
  $("profile-root").textContent = view.root;
  $("f-context").value = view.context;
  $("f-glossary").value = view.glossary;
  $("glossary-name").textContent = view.glossary_file;
  $("f-template").value = view.template;
  $("template-note").textContent = view.template_is_default ? "(built-in default - save to customise)" : "custom";
  $("speakers").innerHTML = view.speakers.length
    ? view.speakers.map((s) => `<li><span>${esc(s.name)}</span><span class="meta">${s.clips} clip(s)</span></li>`).join("")
    : '<li class="muted">No voice clips yet. Promote a verified clip from a meeting, or drop 2-10 s clips named after each person into speakers/.</li>';

  $("recordings").innerHTML = view.recordings.length
    ? view.recordings.map((r) => `
      <li class="${r.name === state.recording ? "active" : ""}">
        <span>${esc(r.name)} <span class="meta">${fmtSize(r.size)}${r.transcribed ? " · transcribed" : ""}</span></span>
        <button class="ghost" data-dry="${esc(r.name)}">Estimate</button>
      </li>`).join("")
    : '<li class="muted">No recordings yet.</li>';

  $("meetings").innerHTML = view.meetings.length
    ? view.meetings.map((m) => `
      <li class="${m.stem === state.stem ? "active" : ""}">
        <span>${esc(m.stem)} <span class="meta">${fmtTime(m.duration)}${m.has_minutes ? " · minutes" : ""}</span></span>
        <button class="ghost" data-open="${esc(m.stem)}">Open</button>
      </li>`).join("")
    : '<li class="muted">Transcribe a recording to create a meeting.</li>';
}

async function saveProfileFile(kind) {
  try {
    await api("PUT", profileUrl(`/files/${kind}`), $(`f-${kind}`).value);
    toast(`Saved ${kind}`);
    await loadProfile();
    if (state.stem) await openMeeting(state.stem);
  } catch (e) { toast(e.message, true); }
}

// ---------------------------------------------------------------- recordings

async function upload(file) {
  try {
    toast(`Uploading ${file.name}...`);
    await api("PUT", profileUrl(`/recordings/${encodeURIComponent(file.name)}`), file);
    state.recording = file.name;
    await loadProfile();
    await estimate(file.name);
  } catch (e) { toast(e.message, true); }
}

function asrBody(recording) {
  const provider = $("asr-provider").value;
  return { recording, provider, speaker_refs: $("speaker-refs").value, api_key: keys()[provider] || undefined };
}

async function estimate(recording) {
  state.recording = recording;
  const box = $("estimate");
  box.classList.remove("hidden");
  box.textContent = "Estimating...";
  try {
    const e = await api("POST", profileUrl("/dry-run"), asrBody(recording));
    const cached = e.cached_parts ? `, ${e.cached_parts} already cached (free)` : "";
    const refs = e.references.length ? `<br>Voice references: ${esc(e.references.join(", "))}` : "";
    box.innerHTML = `<strong>${esc(e.recording)}</strong>: ${fmtTime(e.duration)}, ${fmtSize(e.size)}, ${e.parts} request(s)${cached}.${refs}
      <div class="row"><button class="primary" id="go-transcribe">Transcribe (≈ $${e.estimated_usd.toFixed(2)})</button>
      <span class="muted small">Dry run only so far - nothing has been spent.</span></div>`;
    $("go-transcribe").onclick = () => transcribe(recording);
  } catch (err) {
    box.innerHTML = `<span class="tbc">${esc(err.message)}</span>`;
  }
}

async function transcribe(recording) {
  const button = $("go-transcribe");
  button.disabled = true;
  try {
    const { job } = await api("POST", profileUrl("/transcribe"), asrBody(recording));
    await pollJob(job, async (result) => {
      toast("Transcription finished");
      await loadProfile();
      await openMeeting(result.stem);
    });
  } catch (e) {
    toast(e.message, true);
  } finally {
    button.disabled = false;
  }
}

// ---------------------------------------------------------------- meeting

async function openMeeting(stem, refreshClips = false) {
  state.stem = stem;
  try {
    const m = refreshClips ? await api("POST", meetingUrl("/clips")) : await api("GET", meetingUrl());
    renderMeeting(m);
    await loadProfile();
  } catch (e) { toast(e.message, true); }
}

function renderMeeting(m) {
  state.meeting = m;
  $("meeting").classList.remove("hidden");
  $("meeting-title").textContent = m.stem;
  const chips = [
    `${fmtTime(m.duration)}`,
    `${m.model}`,
    `${m.total_parts} part(s)`,
    m.reference_names.length ? `named by voice: ${m.reference_names.join(", ")}` : null,
    m.folded_labels ? `${m.folded_labels} phantom label(s) → Unclear` : null,
    m.collapsed_loops ? `${m.collapsed_loops} filler loop(s) collapsed` : null,
    `${m.repairs} glossary fix(es)`,
  ].filter(Boolean);
  $("meeting-stats").innerHTML = chips.map((c) => `<span class="chip">${esc(c)}</span>`).join("")
    + (m.unmatched.length ? `<span class="chip warn">unmatched map keys: ${esc(m.unmatched.join(", "))}</span>` : "");

  $("emb-hint").textContent = state.status.embeddings
    ? "Local CPU speaker matching is on."
    : 'Tip: pip install "open-minutes[embeddings]" for local voice-match suggestions.';
  const names = new Set([...m.library, ...Object.values(m.speaker_map)]);
  $("names").innerHTML = [...names].map((n) => `<option value="${esc(n)}">`).join("");

  $("clips").innerHTML = m.clips.length ? m.clips.map((c) => {
    const current = m.speaker_map[c.label] || "";
    const suggestion = c.suggestion
      ? `<div class="suggest muted">Voice match: <strong>${esc(c.suggestion)}</strong> (${c.suggestion_score.toFixed(2)}${c.suggestion_confident ? "" : ", low confidence"})
           <button class="ghost" data-use="${esc(c.label)}" data-name="${esc(c.suggestion)}">Use</button></div>` : "";
    return `<div class="clip">
      <div class="row spread"><span class="label">${esc(c.label)}</span><span class="muted small">[${fmtTime(c.start)} - ${fmtTime(c.end)}] · talks ${Math.round(c.talk_seconds)}s</span></div>
      <audio controls preload="none" src="${meetingUrl(`/clips/${encodeURIComponent(c.file)}`)}"></audio>
      <blockquote>${esc(c.quote)}</blockquote>
      ${suggestion}
      <input list="names" data-label="${esc(c.label)}" value="${esc(current)}" placeholder="Who is this?">
      <label class="small muted"><input type="checkbox" data-promote="${esc(c.file)}" data-for="${esc(c.label)}"> Add this clip to the speaker library</label>
    </div>`;
  }).join("") : '<p class="muted">Every speaker is already named by a voice reference.</p>';

  $("transcript").textContent = m.transcript;
  $("repair-log").textContent = m.repair_log;
  $("minutes").innerHTML = m.minutes ? renderMarkdown(m.minutes) : '<p class="muted">No minutes yet. Generate them with your key, or copy the prompt into your AI IDE.</p>';
  $("minutes-edit").value = m.minutes || "";
  for (const [id, kind] of [["dl-transcript", "transcript"], ["dl-repair", "repair-log"], ["dl-md", "minutes-md"], ["dl-docx", "minutes-docx"], ["dl-map", "speaker-map"]]) {
    $(id).href = meetingUrl(`/download/${kind}`);
  }
}

async function applyNames() {
  const map = {};
  document.querySelectorAll("#clips input[data-label]").forEach((input) => {
    if (input.value.trim()) map[input.dataset.label] = input.value.trim();
  });
  const keep = state.meeting.speaker_map;
  for (const [label, name] of Object.entries(keep)) if (!(label in map) && !state.meeting.clips.some((c) => c.label === label)) map[label] = name;
  try {
    const promotes = [...document.querySelectorAll("#clips input[data-promote]:checked")];
    for (const box of promotes) {
      const name = map[box.dataset.for];
      if (!name) { toast(`Name ${box.dataset.for} before adding its clip to the library`, true); return; }
      await api("POST", meetingUrl("/promote"), { file: box.dataset.promote, name });
    }
    const m = await api("PUT", meetingUrl("/speaker-map"), { map });
    renderMeeting(m);
    toast(`Re-rendered with ${Object.keys(map).length} name(s) - no API cost${promotes.length ? `; ${promotes.length} clip(s) added to library` : ""}`);
  } catch (e) { toast(e.message, true); }
}

async function generate() {
  const provider = $("llm-provider").value;
  const button = $("generate");
  button.disabled = true;
  try {
    const { job } = await api("POST", meetingUrl("/minutes"), { provider, model: $("llm-model").value.trim() || undefined, api_key: keys()[provider] || undefined });
    await pollJob(job, async () => { toast("Minutes ready"); await openMeeting(state.stem); });
  } catch (e) { toast(e.message, true); } finally { button.disabled = false; }
}

async function copyPrompt() {
  const text = await api("GET", meetingUrl("/prompt"), undefined, true);
  try {
    await navigator.clipboard.writeText(text);
    toast("Prompt copied - paste it into Cursor, Claude Code or Codex, then paste the result back here.");
  } catch {
    $("minutes-edit").value = text;
    $("minutes-edit").classList.remove("hidden");
    toast("Clipboard blocked; the prompt is in the editor box.");
  }
}

async function saveMinutes() {
  try {
    await api("PUT", meetingUrl("/minutes"), { minutes: $("minutes-edit").value });
    toast("Minutes saved (.md and .docx)");
    $("minutes-edit").classList.add("hidden");
    $("save-minutes").classList.add("hidden");
    await openMeeting(state.stem);
  } catch (e) { toast(e.message, true); }
}

// ---------------------------------------------------------------- wiring

function wire() {
  $("keys-toggle").onclick = () => $("keys-panel").classList.toggle("hidden");
  for (const p of ["openai", "anthropic", "gemini"]) $(`key-${p}`).addEventListener("input", saveKeys);
  $("forget-keys").onclick = () => { sessionStorage.removeItem(KEY_STORE); loadKeys(); toast("Keys forgotten"); };
  $("new-profile").onclick = newProfile;
  $("create-demo").onclick = newProfile;
  $("profile-select").onchange = async (e) => { state.profile = e.target.value; state.stem = null; $("meeting").classList.add("hidden"); await loadProfile(); };
  document.querySelectorAll(".tabs button").forEach((b) => b.onclick = () => {
    document.querySelectorAll(".tabs button").forEach((x) => x.classList.toggle("active", x === b));
    $("tab-meetings").classList.toggle("hidden", b.dataset.tab !== "meetings");
    $("tab-profile").classList.toggle("hidden", b.dataset.tab !== "profile");
  });
  document.querySelectorAll("[data-save]").forEach((b) => b.onclick = (e) => { e.preventDefault(); saveProfileFile(b.dataset.save); });
  $("upload").onchange = (e) => e.target.files[0] && upload(e.target.files[0]);
  $("recordings").onclick = (e) => { const r = e.target.dataset.dry; if (r) estimate(r); };
  $("meetings").onclick = (e) => { const s = e.target.dataset.open; if (s) openMeeting(s); };
  $("clips").onclick = (e) => {
    if (e.target.dataset.use) document.querySelector(`#clips input[data-label="${CSS.escape(e.target.dataset.use)}"]`).value = e.target.dataset.name;
  };
  $("apply-names").onclick = applyNames;
  $("generate").onclick = generate;
  $("copy-prompt").onclick = copyPrompt;
  $("toggle-edit").onclick = () => { $("minutes-edit").classList.toggle("hidden"); $("save-minutes").classList.toggle("hidden"); };
  $("save-minutes").onclick = saveMinutes;
  $("llm-provider").onchange = () => { $("llm-model").placeholder = state.status.models[$("llm-provider").value]; };
}

async function init() {
  wire();
  loadKeys();
  state.status = await api("GET", "/api/status");
  $("llm-model").placeholder = state.status.models.openai;
  const env = Object.entries(state.status.env_keys).filter(([, v]) => v).map(([k]) => k);
  $("env-keys").textContent = env.length ? `Found in environment: ${env.join(", ")}` : "No keys found in environment.";
  await loadProfiles();
}

init().catch((e) => toast(e.message, true));
