"use strict";
/* The page guests get when they scan the QR code: pick a name, search, add songs. It can only do those things. */
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const T = new URLSearchParams(location.search).get("t") || "";
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
};
let gid = store.get("party.gid");
if (!gid) { gid = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now()); store.set("party.gid", gid); }
let name = store.get("party.name") || "";
let songs = [], added = new Set(), busy = false;

function show(msg) { const m = $("#msg"); m.textContent = msg; m.hidden = !msg; }
let tt;
function toast(msg, bad) { const t = $("#toast"); t.textContent = msg; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false; clearTimeout(tt); tt = setTimeout(() => { t.hidden = true; }, 3500); }
async function call(path, opts) {
  const sep = path.includes("?") ? "&" : "?";
  const r = await fetch(`api/guest/${path}${sep}t=${encodeURIComponent(T)}&gid=${encodeURIComponent(gid)}`, opts);
  const text = await r.text();
  let j = null; try { j = JSON.parse(text); } catch { /* not JSON */ }
  if (!r.ok) { const e = new Error((j && j.detail) || "Something went wrong"); e.status = r.status; throw e; }
  return j;
}

const art = (t) => (t.thumb ? `<img src="${esc(t.thumb)}" alt="" loading="lazy">` : '<div class="ph"></div>');
function paintState(s) {
  const c = s.current, playing = s.state === "playing";
  $("#now").innerHTML = c
    ? `${art(c)}<div><div class="lab">Now playing${playing ? '<span class="eq" aria-hidden="true"><i></i><i></i><i></i></span>' : ""}</div><b>${esc(c.title)}</b><span class="mute">${esc(c.artist)}${c.by ? ` · added by ${esc(c.by)}` : ""}</span></div>`
    : '<div class="ph"></div><div><div class="lab">Now playing</div><b>Nothing yet</b><span class="mute">Add a song to get the party started.</span></div>';
  $("#allow").textContent = s.left > 0 ? `You can add ${s.left} more song${s.left === 1 ? "" : "s"} right now.`
    : `You've used your ${s.per_guest} songs. You can add another in about ${Math.max(1, Math.round(s.wait / 60))} min.`;
  $("#nextH").textContent = s.queue_total ? `Up next · ${s.queue_total}` : "Up next";
  $("#next").innerHTML = s.queue.length
    ? s.queue.map((t) => `<div class="row">${art(t)}<div class="t"><b>${esc(t.title)}</b><span>${esc(t.artist)}${t.by ? ` · ${esc(t.by)}` : ""}</span></div></div>`).join("")
    : '<p class="mute">Nothing queued yet.</p>';
  added = new Set(s.queue.map((t) => t.title + "|" + t.artist).concat(c ? [c.title + "|" + c.artist] : []));
  if (songs.length) paintResults();
}
function paintResults() {
  $("#results").innerHTML = songs.length
    ? `<h2>Results</h2>` + songs.map((t, i) => {
      const done = added.has(t.title + "|" + t.artist);
      return `<div class="row">${art(t)}<div class="t"><b>${esc(t.title)}</b><span>${esc(t.artist)}</span></div><button class="btn add${done ? " done" : ""}" data-i="${i}" ${done ? "disabled" : ""}>${done ? "Added" : "Add"}</button></div>`;
    }).join("") : "";
}
async function refresh() {
  try { paintState(await call("state")); show(""); }
  catch (e) { show(e.message); }
}

$("#searchForm").onsubmit = async (e) => {
  e.preventDefault();
  const q = $("#q").value.trim(); if (!q) return;
  $("#results").innerHTML = '<p class="mute">Searching…</p>';
  try { songs = (await call("search?q=" + encodeURIComponent(q))).songs; paintResults(); if (!songs.length) $("#results").innerHTML = '<p class="mute">Nothing found. Try another search.</p>'; }
  catch (err) { $("#results").innerHTML = ""; toast(err.message, true); }
};
$("#results").onclick = async (e) => {
  const b = e.target.closest(".add"); if (!b || busy) return;
  busy = true; b.disabled = true; b.textContent = "…";
  const t = songs[+b.dataset.i];
  try {
    const r = await call("add", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ gid, name, track: t }) });
    toast(r.position > 1 ? `Added. You're number ${r.position} in the queue.` : "Added. It's next!");
    added.add(t.title + "|" + t.artist); await refresh();
  } catch (err) { toast(err.message, true); b.disabled = false; b.textContent = "Add"; }
  busy = false;
};
function enter() { $("#who").hidden = true; $("#app").hidden = false; $("#me").textContent = `You're ${name}.`; refresh(); }
$("#nameForm").onsubmit = (e) => { e.preventDefault(); name = $("#nameIn").value.trim().slice(0, 24); if (!name) return; store.set("party.name", name); enter(); };
$("#rename").onclick = () => { $("#app").hidden = true; $("#who").hidden = false; $("#nameIn").value = name; $("#nameIn").focus(); };

if (!T) show("Scan the QR code to join the party.");
else if (name) enter();
else { $("#who").hidden = false; refresh(); }
setInterval(() => { if (!document.hidden && !$("#app").hidden) refresh(); }, 5000);
