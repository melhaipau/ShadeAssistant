"use strict";
const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (s) => (s || s === 0) ? Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0") : "";

const I = {
  party: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/></svg>',
  video: '<svg viewBox="0 0 24 24"><rect x="3" y="6" width="13" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="2"/><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" d="M16 10.5l5-3v9l-5-3z"/></svg>',
  heartO: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" d="M12 20.5l-1.4-1.3C5.9 14.9 3 12.3 3 9.1 3 6.5 5 4.5 7.5 4.5c1.7 0 3.4.9 4.5 2.3 1.1-1.4 2.8-2.3 4.5-2.3C19 4.5 21 6.5 21 9.1c0 3.2-2.9 5.8-7.6 10.1z"/></svg>',
  chev: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" d="M9 6l6 6-6 6"/></svg>',
  clock: '<svg viewBox="0 0 24 24" width="18" height="18"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M12 7v5l3 2M12 3a9 9 0 100 18 9 9 0 000-18z"/></svg>',
  play: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M8 5v14l11-7z"/></svg>',
  pause: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M7 5h4v14H7zm6 0h4v14h-4z"/></svg>',
  next: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M6 6l9 6-9 6zM17 6h2v12h-2z"/></svg>',
  prev: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M18 6l-9 6 9 6zM5 6h2v12H5z"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M12 5v14M5 12h14"/></svg>',
  queue: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M4 7h12M4 12h12M4 17h7M18 14v6l4-3z"/></svg>',
  shuffle: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M3 7h3c5 0 7 10 12 10h3M3 17h3c1.5 0 2.6-.8 3.6-2M14 9c1-1.2 2.2-2 4-2h3M18 4l3 3-3 3M18 14l3 3-3 3"/></svg>',
  home: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/></svg>',
  list: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M4 6h16M4 12h16M4 18h10"/></svg>',
  disc: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="2.5" fill="currentColor"/></svg>',
  heart: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M12 20.5l-1.4-1.3C5.9 14.9 3 12.3 3 9.1 3 6.5 5 4.5 7.5 4.5c1.7 0 3.4.9 4.5 2.3 1.1-1.4 2.8-2.3 4.5-2.3C19 4.5 21 6.5 21 9.1c0 3.2-2.9 5.8-7.6 10.1z"/></svg>',
  stop: '<svg viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/></svg>',
  close: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M6 6l12 12M18 6L6 18"/></svg>',
  link: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1"/></svg>',
};

const S = {
  sp: { configured: false, connected: false, name: "" },
  tracks: [],           // tracks currently listed on screen
  detail: null,         // last opened playlist/album
  player: localStorage.getItem("player") || "",
  now: null,
  library: null,
  likedNext: null,
};

/* ───────── helpers ───────── */
let toastTimer;
function toast(msg, bad = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "on" + (bad ? " bad" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = ""), 3200);
}

async function api(path, opts) {
  const r = await fetch("api/" + path, opts);
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch { /* keep statusText */ }
    throw new Error(msg);
  }
  return r.json();
}
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function cover(url, fallback = I.disc) {
  return `<div class="cover" ${url ? `style="background-image:url('${esc(url)}')"` : ""}>${url ? "" : fallback}</div>`;
}

/* ───────── track lists ───────── */
const albumHref = (id) => (/^[A-Za-z0-9]{22}$/.test(id) ? "#/album/" : "#/ytalbum/") + encodeURIComponent(id);
const likeBtn = (on, i) => `<button class="ib like${on ? " on" : ""}" data-act="like" ${i != null ? `data-i="${i}"` : ""} aria-pressed="${!!on}" aria-label="${on ? "Remove from Liked Songs" : "Add to Liked Songs"}" title="${on ? "Remove from Liked Songs" : "Add to Liked Songs"}">${on ? I.heart : I.heartO}</button>`;
function setLike(btn, on) {
  btn.classList.toggle("on", on); btn.setAttribute("aria-pressed", on); btn.innerHTML = on ? I.heart : I.heartO;
  const t = on ? "Remove from Liked Songs" : "Add to Liked Songs"; btn.title = t; btn.setAttribute("aria-label", t);
}
function trackRows(tracks, { playFromHere = false, allLiked = false } = {}) {
  S.tracks = tracks;
  S.playFromHere = playFromHere;
  if (allLiked) tracks.forEach((t) => { if (t.liked === undefined) t.liked = true; });
  setTimeout(markSaved, 0);
  if (!tracks.length) return '<div class="empty">Nothing here yet.</div>';
  return '<div class="rows">' + tracks.map((t, i) => `
    <div class="row">
      <div class="ra">
        <button class="ib" data-act="play" data-i="${i}" aria-label="Play ${esc(t.title)}" title="Play">${I.play}</button>
        <button class="ib" data-act="queue" data-i="${i}" aria-label="Add ${esc(t.title)} to queue" title="Add to queue">${I.plus}</button>
      </div>
      ${t.thumb ? `<img src="${esc(t.thumb)}" alt="" loading="lazy">` : '<div class="ph"></div>'}
      <div class="t"><b>${esc(t.title)}</b><span>${esc(t.artist)}${t.by ? ` · added by ${esc(t.by)}` : ""}</span></div>
      <div class="al">${t.album_id ? `<a href="${albumHref(t.album_id)}">${esc(t.album || "")}</a>` : esc(t.album || "")}</div>
      <div class="du">${fmt(t.duration)}</div>
      <div class="rl">${likeBtn(t.liked, i)}</div>
    </div>`).join("") + "</div>";
}

/* Which of the listed songs are already in Liked Songs (only the ones Spotify gave us an id for). */
async function markSaved() {
  if (!S.sp.connected) return;
  const list = S.tracks, ids = list.filter((t) => t.spotify_id && t.liked === undefined).slice(0, 50).map((t) => t.spotify_id);
  if (!ids.length) return;
  try {
    const r = await post("spotify/saved", { kind: "track", ids });
    if (list !== S.tracks) return;
    list.forEach((t, i) => {
      if (t.spotify_id && t.spotify_id in r) { t.liked = r[t.spotify_id]; const b = document.querySelector(`.like[data-i="${i}"]`); if (b) setLike(b, t.liked); }
    });
  } catch { /* hearts just stay empty */ }
}

async function toggleLike(t, btn) {
  if (!S.sp.connected) { toast("Connect Spotify first to like songs", true); return; }
  const want = !t.liked;
  btn.disabled = true;
  try {
    const r = await post("spotify/save", { kind: "track", id: t.spotify_id, title: t.title, artist: t.artist, duration: t.duration, saved: want });
    t.spotify_id = r.id; t.liked = r.saved;
    setLike(btn, t.liked);
    toast(want ? "Added to Liked Songs" : "Removed from Liked Songs");
    S.cache = {}; if (S.likedLoaded) S.likedLoaded = false;
    if (btn.id === "bLike" || btn.id === "nLike") { setLike($("#bLike"), t.liked); } else syncBarHeart(t);
  } catch (e) { toast(e.message, true); }
  btn.disabled = false;
}
/* The player-bar heart follows the playing song. */
S.np = { key: null };
async function syncBarHeart(done) {
  const c = S.now && S.now.current, btn = $("#bLike");
  if (!c || !S.sp.connected) { btn.hidden = true; S.np.key = null; return; }
  btn.hidden = false;
  if (done && done.title === c.title && done.artist === c.artist) { S.np.cur = { ...c, spotify_id: done.spotify_id, liked: done.liked }; setLike(btn, !!done.liked); return; }
  const key = c.id || c.title + c.artist;
  if (S.np.key === key) return;
  S.np.key = key; S.np.cur = { ...c, liked: false }; setLike(btn, false);
  try {
    const r = await post("spotify/lookup", { kind: "track", id: c.spotify_id, title: c.title, artist: c.artist, duration: c.duration });
    if (S.np.key === key) { S.np.cur.spotify_id = r.id; S.np.cur.liked = r.saved; setLike(btn, r.saved); }
  } catch { /* leave the empty heart; clicking will try again */ }
}

async function sendPlay(tracks, mode = "play", shuffle = false) {
  if (!S.player) return toast("Pick a speaker first", true);
  try {
    await post("play", { entity_id: S.player, tracks, mode, shuffle });
    toast(mode === "add" ? "Added to queue" : mode === "next" ? "Playing next" : "Playing");
    pollNow();
  } catch (e) { toast(e.message, true); }
}

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]");
  if (!b) return;
  const act = b.dataset.act, i = +b.dataset.i;
  if (act === "play") {
    const list = S.playFromHere ? S.tracks.slice(i) : [S.tracks[i]];
    sendPlay(list, "play");
  } else if (act === "queue") sendPlay([S.tracks[i]], "add");
  else if (act === "playall") sendPlay(S.tracks, "play");
  else if (act === "shuffleall") sendPlay(S.tracks, "play", true);
  else if (act === "more") loadMoreLiked();
  else if (act === "like") toggleLike(b.id === "bLike" || b.id === "nLike" ? S.np.cur : S.tracks[i], b);
  else if (act === "albumsave") toggleAlbumSave(b);
  else if (act === "plsave") togglePlSave(b);
  else if (act === "autofull") $("#vAuto").click();
  else if (act === "login") spLogin();
  else if (act === "qjump") queueOp("queue/jump", i);
  else if (act === "qremove") queueOp("queue/remove", i);
  else if (act === "qclear") control("clear");
  else if (act === "stopall") stopAll();
  else if (act === "logout") spLogout();
});

/* ───────── router ───────── */
const NAV = [
  ["#/home", "Home", I.home],
  ["#/playlists", "Playlists", I.list],
  ["#/albums", "Albums", I.disc],
  ["#/liked", "Liked songs", I.heart],
  ["#/video", "Video", I.video],
  ["#/queue", "Queue", I.queue],
  ["#/party", "Party", I.party],
  ["#/connect", "Spotify", I.link],
];

function renderNav(route) {
  $("#nav").innerHTML = NAV.map(([h, label, icon]) =>
    `<a href="${h}" ${route.startsWith(h) ? 'aria-current="page"' : ""}>${icon}<span>${label}</span>${h === "#/queue" && S.now && S.now.queue_total ? `<em class="count">${S.now.queue_total}</em>` : ""}</a>`).join("");
  $("#spot").innerHTML = S.sp.connected
    ? `<b>Spotify connected</b>${esc(S.sp.name)}`
    : `<b>Spotify</b>Connect to see your playlists and albums.`;
  $("#spot").innerHTML += `<div class="ver">SpotTube ${UI_VERSION}${S.appVersion && S.appVersion !== UI_VERSION ? ` · app ${esc(S.appVersion)}` : ""}</div>`;
}

async function route() {
  const hash = location.hash || "#/home";
  const [, name, arg] = hash.match(/^#\/([^/]*)\/?(.*)$/) || [];
  renderNav(hash);
  syncVideo();
  const v = $("#view");
  v.innerHTML = '<div class="empty">Loading…</div>';
  $("#main").scrollTop = 0;
  try {
    if (name === "search") await viewSearch(decodeURIComponent(arg));
    else if (name === "playlists") await viewPlaylists();
    else if (name === "albums") await viewAlbums();
    else if (name === "liked") await viewLiked();
    else if (name === "playlist") await viewDetail("playlist", arg);
    else if (name === "album") await viewDetail("album", arg);
    else if (name === "ytalbum") await viewDetail("ytalbum", arg);
    else if (name === "ytplaylist") await viewDetail("ytplaylist", arg);
    else if (name === "queue") paintQueue();
    else if (name === "party") await viewParty();
    else if (name === "video") viewVideo();
    else if (name === "now") viewNow();
    else if (name === "connect") viewConnect();
    else await viewHome();
  } catch (e) {
    v.innerHTML = `<div class="note err" role="alert">${esc(e.message)}</div>`;
  }
}

function needSpotify() {
  if (S.sp.connected) return null;
  return `<div class="note"><b>Spotify isn't connected.</b><p class="muted">Connect it to browse your playlists, albums and liked songs here.</p>
    <a class="btn pri" href="#/connect">Set up Spotify</a></div>`;
}

/* ───────── views ───────── */
function greeting() {
  const h = new Date().getHours();
  return h < 5 ? "Still up?" : h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

async function library() {
  if (!S.library) {
    const [playlists, albums] = await Promise.all([api("spotify/playlists"), api("spotify/albums")]);
    S.library = { playlists, albums };
  }
  return S.library;
}

const plTile = (p) => `<a class="tile" href="#/playlist/${esc(p.id)}">${cover(p.image, I.list)}<b>${esc(p.name)}</b><span>${p.owner ? esc(p.owner) : "Playlist"}</span></a>`;
const alTile = (a) => `<a class="tile" href="#/album/${esc(a.id)}">${cover(a.image)}<b>${esc(a.name)}</b><span>${esc(a.artist)}${a.year ? " · " + esc(a.year) : ""}</span></a>`;

const UI_VERSION = "0.19.0";
const HOME_TTL = 5 * 60 * 1000;
const feedCard = (c) => {
  const liked = c.kind === "liked";
  const href = liked ? "#/liked" : `#/${esc(c.kind)}/${esc(c.id)}`;
  const cv = liked ? `<div class="cover">${I.heart.replace("<svg", '<svg width="56" height="56"')}</div>` : cover(c.image, c.kind === "album" ? I.disc : I.list);
  return `<a class="tile ${liked ? "liked" : ""}" href="${href}">${cv}<b>${esc(c.title)}</b><span>${esc(c.subtitle)}</span></a>`;
};

/* Small cache so going back to Home doesn't refetch everything. */
S.cache = {};
async function cached(path) {
  const hit = S.cache[path];
  if (hit && Date.now() - hit.at < HOME_TTL) return hit.data;
  const data = await api(path);
  S.cache[path] = { at: Date.now(), data };
  return data;
}

function when(date) {
  if (!date || date.length !== 10) return date || "";
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const days = Math.round((new Date(date + "T00:00:00") - today) / 864e5);
  if (days === 0) return "Today";
  if (days === 1) return "Tomorrow";
  if (days === -1) return "Yesterday";
  if (days < 0 && days > -14) return `${-days} days ago`;
  if (days > 1 && days < 14) return `in ${days} days`;
  return new Date(date + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

const releaseTile = (r) => {
  const sub = [r.artist, r.type, when(r.date)].filter(Boolean).join(" · ");
  const inner = `${cover(r.image)}<b>${esc(r.title)}</b><span>${esc(sub)}</span>`;
  return r.kind === "album" && r.id ? `<a class="tile" href="#/album/${esc(r.id)}">${inner}</a>` : `<div class="tile">${inner}</div>`;
};

/* The quick-access grid: Liked Songs, what's pinned on Spotify, what you played last, then your playlists. */
function quickItems(lib) {
  const all = [...lib.playlists.map((p) => ({ ...p, kind: "playlist" })), ...lib.albums.map((a) => ({ ...a, kind: "album" }))];
  const out = [{ kind: "liked", id: "liked", name: "Liked Songs" }], seen = new Set(["liked"]);
  const push = (x) => { const k = x.kind + x.id; if (out.length < 8 && !seen.has(k)) { seen.add(k); out.push(x); } };
  all.filter((x) => x.pinned).forEach(push);
  all.filter((x) => x.played).sort((a, b) => b.played - a.played).forEach(push);
  lib.playlists.forEach((p) => push({ ...p, kind: "playlist" }));
  return out;
}
const quickGrid = (lib) => `<div class="quick">${quickItems(lib).map((x) => {
  const href = x.kind === "liked" ? "#/liked" : `#/${x.kind}/${esc(x.id)}`;
  const cv = x.kind === "liked" ? `<div class="cv liked">${I.heart}</div>` : `<div class="cv" ${x.image ? `style="background-image:url('${esc(x.image)}')"` : ""}></div>`;
  return `<a class="qt" href="${href}">${cv}<b>${esc(x.name)}</b></a>`;
}).join("")}</div>`;

async function viewHome() {
  const token = (S.homeToken = (S.homeToken || 0) + 1);
  const live = () => token === S.homeToken && (location.hash || "#/home") === "#/home";
  const put = (id, html) => { if (live()) { const el = $(id); if (el) el.innerHTML = html; } };
  const shelf = (title, tiles) => tiles ? `<h2>${esc(title)}</h2><div class="shelfwrap"><button class="sh-btn l" data-dir="-1" aria-label="Scroll left" hidden>${I.chev}</button><div class="shelf">${tiles}</div><button class="sh-btn r" data-dir="1" aria-label="Scroll right" hidden>${I.chev}</button></div>` : "";
  let html = `<h1>${greeting()}</h1>`;
  if (!S.sp.connected) {
    $("#view").innerHTML = html + `<div class="note"><b>Search above to play anything from YouTube Music.</b>
      <p class="muted">Want your own playlists and albums here too? Connect Spotify. A free account works.</p>
      <a class="btn pri" href="#/connect">Set up Spotify</a></div>`;
    return;
  }
  $("#view").innerHTML = html + '<div id="hQuick"></div><div id="hNew"></div><div id="hSoon"></div><div id="hFeed"></div><div id="hAlbums"></div><div id="hNote"></div>';
  const fail = (what) => (e) => put("#hNote", `<p class="muted">${esc(what)} isn't available right now (${esc(e.message)}).</p>` + ((live() && $("#hNote")) ? $("#hNote").innerHTML : ""));

  library().then((lib) => {
    put("#hQuick", quickGrid(lib));
    put("#hAlbums", shelf("Your albums", lib.albums.slice(0, 15).map(alTile).join("")));
  }).catch(fail("Your library"));

  cached("spotify/new-releases").then((r) => put("#hNew", shelf("New releases", r.map(releaseTile).join("")))).catch(fail("New releases"));

  const soon = (tries = 0) => cached("spotify/upcoming").then((u) => {
    put("#hSoon", shelf("Coming soon", u.items.map(releaseTile).join("")));
    if (u.scanning && live() && tries < 8) { delete S.cache["spotify/upcoming"]; setTimeout(() => live() && soon(tries + 1), 10000); }
  }).catch(fail("Coming soon"));
  soon();

  cached("spotify/home").then((shelves) => put("#hFeed", shelves.map((s) => shelf(s.title, s.items.map(feedCard).join(""))).join("")))
    .catch(fail("Spotify's own shelves (Made for you and more)"));
}

/* Search history, kept in this browser. */
const HIST_KEY = "spottube.searches";
const history = () => { try { return JSON.parse(localStorage.getItem(HIST_KEY)) || []; } catch { return []; } };
const saveHistory = (h) => { try { localStorage.setItem(HIST_KEY, JSON.stringify(h.slice(0, 20))); } catch {} };
const addHistory = (q) => saveHistory([q, ...history().filter((x) => x.toLowerCase() !== q.toLowerCase())]);
const histHtml = (items) => items.map((q) => `<div class="hrow"><a href="#/search/${encodeURIComponent(q)}">${I.clock}<span>${esc(q)}</span></a><button data-del="${esc(q)}" aria-label="Remove ${esc(q)}">&times;</button></div>`).join("");

async function viewSearch(q) {
  $("#q").value = q;
  if (!q) {
    const h = history();
    $("#view").innerHTML = h.length
      ? `<div class="hhead"><h2>Recent searches</h2><button class="btn" id="hClear">Clear all</button></div><div class="hist">${histHtml(h)}</div>`
      : '<div class="empty">Type a song, artist or album above.</div>';
    return;
  }
  addHistory(q);
  const res = await api("search?q=" + encodeURIComponent(q) + "&limit=30");
  const albums = res.albums.length ? `<h2>Albums</h2><div class="shelfwrap"><button class="sh-btn l" data-dir="-1" aria-label="Scroll left" hidden>${I.chev}</button><div class="shelf">${res.albums.map((a) =>
    `<a class="tile" href="#/ytalbum/${esc(a.id)}">${cover(a.image, I.disc)}<b>${esc(a.title)}</b><span>${esc([a.artist, a.type, a.year].filter(Boolean).join(" · "))}</span></a>`).join("")}</div><button class="sh-btn r" data-dir="1" aria-label="Scroll right" hidden>${I.chev}</button></div>` : "";
  const pls = (res.playlists || []).length ? `<h2>Playlists</h2><div class="shelfwrap"><button class="sh-btn l" data-dir="-1" aria-label="Scroll left" hidden>${I.chev}</button><div class="shelf">${res.playlists.map((p) =>
    `<a class="tile" href="#/ytplaylist/${esc(p.id)}">${cover(p.image, I.list)}<b>${esc(p.title)}</b><span>${esc([p.by, p.count ? p.count + " songs" : ""].filter(Boolean).join(" · ") || "Playlist")}</span></a>`).join("")}</div><button class="sh-btn r" data-dir="1" aria-label="Scroll right" hidden>${I.chev}</button></div>` : "";
  $("#view").innerHTML = `<h1>Results for “${esc(q)}”</h1>` + albums + pls + (res.songs.length ? `<h2>Songs</h2>` + trackRows(res.songs) : "") +
    (res.songs.length || res.albums.length || (res.playlists || []).length ? "" : '<div class="empty">Nothing found. Try a different spelling.</div>');
}

const ytPlTile = (p) => `<a class="tile" href="#/ytplaylist/${esc(p.id)}">${cover(p.image, I.list)}<b>${esc(p.title)}</b><span>${esc([p.by, p.count ? p.count + " songs" : ""].filter(Boolean).join(" · ") || "Playlist")}</span></a>`;
async function viewPlaylists() {
  const saved = await api("saved_playlists").catch(() => []);
  const savedHtml = saved.length ? `<h2>Saved from search</h2><div class="grid">${saved.map(ytPlTile).join("")}</div>` : "";
  if (!S.sp.connected) {
    $("#view").innerHTML = "<h1>Playlists</h1>" + savedHtml + needSpotify() +
      (saved.length ? "" : '<p class="muted">Playlists you save from search show up here too.</p>');
    return;
  }
  const { playlists } = await library();
  $("#view").innerHTML = `<h1>Playlists</h1>` + savedHtml + (saved.length ? "<h2>From Spotify</h2>" : "") +
    (playlists.length ? `<div class="grid">${playlists.map(plTile).join("")}</div>` : '<div class="empty">No playlists found.</div>');
}

async function viewAlbums() {
  const gate = needSpotify(); if (gate) { $("#view").innerHTML = "<h1>Albums</h1>" + gate; return; }
  const { albums } = await library();
  $("#view").innerHTML = `<h1>Albums</h1>` + (albums.length ? `<div class="grid">${albums.map(alTile).join("")}</div>` : '<div class="empty">No saved albums.</div>');
}

let liked = [];
async function viewLiked() {
  const gate = needSpotify(); if (gate) { $("#view").innerHTML = "<h1>Liked songs</h1>" + gate; return; }
  const j = await api("spotify/liked?offset=0");
  liked = j.tracks; S.likedNext = j.next; S.likedTotal = j.total;
  paintLiked();
}
function paintLiked() {
  $("#view").innerHTML = `<h1>Liked songs</h1>
    <p class="muted">${S.likedTotal} songs</p>
    <div class="acts"><button class="btn pri" data-act="playall">Play</button><button class="btn" data-act="shuffleall">Shuffle</button></div>
    ${trackRows(liked, { playFromHere: true, allLiked: true })}
    ${S.likedNext != null ? '<div class="acts"><button class="btn" data-act="more">Load more</button></div>' : ""}`;
}
async function loadMoreLiked() {
  try {
    const j = await api("spotify/liked?offset=" + S.likedNext);
    liked = liked.concat(j.tracks); S.likedNext = j.next; paintLiked();
  } catch (e) { toast(e.message, true); }
}

async function viewDetail(kind, id) {
  const yt = kind === "ytalbum" || kind === "ytplaylist";
  const gate = yt ? null : needSpotify(); if (gate) { $("#view").innerHTML = gate; return; }
  const d = await api(`${kind === "ytalbum" ? "ytm/album" : kind === "ytplaylist" ? "ytm/playlist" : "spotify/" + kind}/${encodeURIComponent(id)}`);
  if (kind === "ytalbum") kind = "album"; else if (kind === "ytplaylist") kind = "playlist";
  const meta = kind === "album" ? `${esc(d.owner)}${d.year ? " · " + esc(d.year) : ""}` : `By ${esc(d.owner || "Spotify")}`;
  $("#view").innerHTML = `<div class="hero">${cover(d.image)}<div><span class="muted">${kind === "album" ? "Album" : "Playlist"}</span>
    <h1>${esc(d.name)}</h1><span class="muted">${meta} · ${d.tracks.length} songs</span>
    <div class="acts"><button class="btn pri" data-act="playall">Play</button><button class="btn" data-act="shuffleall">Shuffle</button>${kind === "album" ? '<button class="btn" data-act="albumsave" id="albSave" hidden></button>' : ""}${yt && kind === "playlist" ? '<button class="btn" data-act="plsave" id="plSave" hidden></button>' : ""}</div></div></div>
    ${trackRows(d.tracks, { playFromHere: true })}`;
  if (yt && kind === "playlist") initPlSave({ id, title: d.name, by: d.owner || "", count: d.tracks.length, image: d.image || null });
  if (kind === "album") initAlbumSave(yt ? { title: d.name, artist: d.owner } : { id });
}

/* "Save to my playlists": keeps a YouTube Music playlist from search in SpotTube's Playlists page. */
async function initPlSave(info) {
  const btn = $("#plSave"); if (!btn) return;
  btn.hidden = false; btn.dataset.info = JSON.stringify(info);
  const saved = await api("saved_playlists").catch(() => []);
  setPlSave(btn, saved.some((x) => x.id === info.id.replace(/^VL/, "")));
}
const setPlSave = (btn, on) => { btn.dataset.on = on ? "1" : ""; btn.textContent = on ? "Saved to my playlists ✓" : "Save to my playlists"; btn.classList.toggle("on", !!on); };
async function togglePlSave(btn) {
  const info = JSON.parse(btn.dataset.info), on = !!btn.dataset.on;
  btn.disabled = true;
  try {
    if (on) await api("saved_playlists/" + encodeURIComponent(info.id.replace(/^VL/, "")), { method: "DELETE" });
    else await post("saved_playlists", info);
    setPlSave(btn, !on); toast(on ? "Removed from your playlists" : "Saved. Find it under Playlists");
  } catch (e) { toast(e.message, true); }
  btn.disabled = false;
}

/* "Add to library": saves the album on Spotify (synced to every Spotify app). YouTube Music albums are matched by name. */
async function initAlbumSave(info) {
  const btn = $("#albSave"); if (!btn || !S.sp.connected) return;
  S.album = { ...info, saved: false };
  try {
    if (info.id) { const r = await post("spotify/saved", { kind: "album", ids: [info.id] }); S.album.saved = !!r[info.id]; S.album.sid = info.id; }
    else { const r = await post("spotify/lookup", { kind: "album", title: info.title, artist: info.artist }); S.album.saved = r.saved; S.album.sid = r.id; if (!r.id) return; }
  } catch { return; }
  if ($("#albSave") === btn) paintAlbumSave(btn);
}
function paintAlbumSave(btn) {
  btn.hidden = false;
  btn.innerHTML = (S.album.saved ? I.heart : I.heartO) + (S.album.saved ? " In your library" : " Add to library");
  btn.classList.toggle("on", S.album.saved);
}
async function toggleAlbumSave(btn) {
  const a = S.album; if (!a) return;
  btn.disabled = true;
  try {
    const r = await post("spotify/save", { kind: "album", id: a.sid, title: a.title, artist: a.artist, saved: !a.saved });
    a.sid = r.id; a.saved = r.saved; paintAlbumSave(btn);
    S.library = null; S.cache = {};
    toast(r.saved ? "Album added to your Spotify library" : "Album removed from your library");
  } catch (e) { toast(e.message, true); }
  btn.disabled = false;
}

async function refreshStatus() {
  try { S.sp = await api("spotify/status"); } catch { /* keep defaults */ }
}

/* ───────── party: let guests add songs by scanning a QR code ───────── */
let partyTimer;
async function viewParty() {
  const [p, players] = await Promise.all([api("party"), api("players").catch(() => [])]);
  const list = Array.isArray(players) ? players : (players.players || []);
  const speakers = list.map((x) => `<option value="${esc(x.entity_id)}" ${x.entity_id === (p.entity_id || S.player) ? "selected" : ""}>${esc(x.name || x.entity_id)}</option>`).join("");
  let qr = "";
  if (p.url) { try { qr = QR.svg(p.url, { ecl: "M", margin: 2 }); } catch (e) { qr = `<p class="muted">${esc(e.message)}</p>`; } }
  $("#view").innerHTML = `<h1>Party</h1>
    <p class="muted" style="max-width:620px">Show this code and anyone on your Wi-Fi can scan it, pick a name, search for songs and add them to the queue from their own phone. They can't do anything else: no skipping, no volume, no changes to your account.</p>
    ${!p.base_url_set ? '<div class="note err">Set <b>base_url</b> in the app configuration (for example http://192.168.1.11:8099) so the QR code can point at your Home Assistant.</div>' : ""}
    <div class="partybox">
      <div class="qrcol">
        <div class="qrbox ${p.enabled ? "" : "off"}">${qr || '<p class="muted">No address yet.</p>'}</div>
        ${p.enabled ? "" : '<p class="muted">Party mode is off, so guests can\'t use this code yet.</p>'}
        <div class="qrbtns">
          <button class="btn ${p.enabled ? "" : "pri"}" id="pToggle">${p.enabled ? "Turn party mode off" : "Turn party mode on"}</button>
          <button class="btn" id="pBig" ${qr && p.url ? "" : "disabled"}>Show big on screen</button>
        </div>
      </div>
      <div class="setcol">
        <h2>Songs go to</h2>
        <select id="pSpeaker" aria-label="Speaker for guests' songs"><option value="">Choose a speaker…</option>${speakers}</select>
        <h2>Link</h2>
        <div class="linkrow"><input id="pUrl" readonly value="${esc(p.url)}" aria-label="Guest link"><button class="btn" id="pCopy" ${p.url ? "" : "disabled"}>Copy</button></div>
        <h2>Rules</h2>
        <div class="rules">
          <label>Songs per guest<input id="pPer" type="number" min="1" max="50" value="${p.per_guest}"></label>
          <label>in this many minutes<input id="pWin" type="number" min="1" max="240" value="${p.window_min}"></label>
          <label>Queue limit<input id="pMax" type="number" min="1" max="200" value="${p.max_queue}"></label>
          <label>Longest song (min, 0 = any)<input id="pLen" type="number" min="0" max="60" value="${p.max_minutes}"></label>
        </div>
        <p><button class="btn" id="pSave">Save rules</button> <button class="btn" id="pReset" title="Makes the old QR code stop working">Make a new code</button></p>
        ${p.locked ? '<p class="muted">The controls are locked to Home Assistant (lock_admin is on), so guests can only use the party page.</p>'
    : '<p class="muted">Tip: anyone who knows your Home Assistant address and port can still open all of SpotTube. Turn on <b>lock_admin</b> in the app configuration to keep the controls to Home Assistant only.</p>'}
        <h2>Guests</h2>
        <div id="pGuests">${p.guests.length ? p.guests.map((g) => `<span class="chip">${esc(g.name)} <em>${g.adds}</em></span>`).join("") : '<span class="muted">Nobody yet.</span>'}</div>
      </div>
    </div>`;
  const set = async (body) => { await post("party", body); viewParty(); };
  $("#pToggle").onclick = async () => {
    try {
      const sp = $("#pSpeaker").value || S.player;
      if (!p.enabled && !sp) return toast("Choose a speaker first", true);
      await set({ enabled: !p.enabled, entity_id: sp || undefined });
    } catch (e) { toast(e.message, true); }
  };
  $("#pSpeaker").onchange = (e) => set({ entity_id: e.target.value }).then(() => toast("Speaker saved")).catch((x) => toast(x.message, true));
  $("#pSave").onclick = () => set({ per_guest: +$("#pPer").value, window_min: +$("#pWin").value, max_queue: +$("#pMax").value, max_minutes: +$("#pLen").value }).catch((x) => toast(x.message, true));
  $("#pReset").onclick = async () => { if (confirm("Make a new code? The old QR code and link will stop working.")) { await post("party/reset", {}); viewParty(); } };
  $("#pCopy").onclick = async () => { try { await navigator.clipboard.writeText(p.url); toast("Link copied"); } catch { $("#pUrl").select(); toast("Press Ctrl+C to copy"); } };
  $("#pBig").onclick = () => bigQr(p.url);
  clearInterval(partyTimer);
  partyTimer = setInterval(async () => {
    if (!location.hash.startsWith("#/party")) return clearInterval(partyTimer);
    try { const q = await api("party"); $("#pGuests").innerHTML = q.guests.length ? q.guests.map((g) => `<span class="chip">${esc(g.name)} <em>${g.adds}</em></span>`).join("") : '<span class="muted">Nobody yet.</span>'; } catch { /* ignore */ }
  }, 10000);
}
function bigQr(url) {
  const o = document.createElement("div"); o.className = "qrbig"; o.setAttribute("role", "dialog"); o.setAttribute("aria-label", "Scan to add songs");
  o.innerHTML = `<div class="qrbig-in"><h2>Scan to add songs</h2><div class="qrbig-code">${QR.svg(url, { ecl: "M", margin: 2 })}</div><p>Join the party and pick the music</p><button class="btn pri" autofocus>Close</button></div>`;
  const close = () => { o.remove(); document.removeEventListener("keydown", esc2); };
  const esc2 = (e) => { if (e.key === "Escape") close(); };
  o.onclick = (e) => { if (e.target === o || e.target.closest("button")) close(); };
  document.addEventListener("keydown", esc2);
  document.body.append(o);
}

function viewConnect() {
  const sp = S.sp;
  $("#view").innerHTML = `<h1>Spotify</h1>` + (sp.connected
    ? `<div class="note"><b>Connected${sp.name ? " as " + esc(sp.name) : ""}.</b><p class="muted">Your playlists, saved albums and liked songs show up in the sidebar. Songs play from their matching YouTube Music recording. A free account is fine.</p>
        <button class="btn" data-act="logout">Disconnect</button></div>`
    : `<div class="note"><p style="margin-top:0">Sign in with the cookie your browser already has from Spotify. No developer app and no Premium needed.</p>
      <ol class="steps">
        <li>In your browser, log in at <a href="https://open.spotify.com" target="_blank" rel="noopener"><u>open.spotify.com</u></a>.</li>
        <li>Open developer tools (F12), then <b>Application</b> (Chrome, Edge) or <b>Storage</b> (Firefox) and <b>Cookies</b> → <code>https://open.spotify.com</code>.</li>
        <li>Copy the value of the cookie named <code>sp_dc</code> and paste it below.</li>
      </ol>
      <div class="field"><input id="cookie" type="password" autocomplete="off" placeholder="sp_dc value" aria-label="sp_dc cookie"><button class="btn pri" data-act="login">Connect</button></div>
      <p class="muted" style="margin-bottom:0">The cookie works like a login for your Spotify account. It stays in this app's private storage and is only sent to Spotify. Use at your own risk: this isn't an official Spotify feature, and it breaks Spotify's terms of use. Changing your Spotify password signs this out.</p>
    </div>`);
}

async function spLogin() {
  const cookie = ($("#cookie") || {}).value || "";
  if (!cookie.trim()) return toast("Paste the sp_dc value first", true);
  const btn = $('[data-act="login"]'); if (btn) btn.disabled = true;
  try {
    await post("spotify/login", { cookie });
    S.library = null; await refreshStatus(); toast("Spotify connected"); location.hash = "#/home"; route();
  } catch (e) { toast(e.message, true); if (btn) btn.disabled = false; }
}
async function spLogout() {
  await post("spotify/logout", {}); S.library = null; await refreshStatus(); toast("Disconnected"); route();
}

/* ───────── queue ───────── */
async function queueOp(path, index) {
  if (!S.player) return;
  try { await post(path, { entity_id: S.player, index }); await pollNow(true); }
  catch (e) { toast(e.message, true); pollNow(true); }
}

function queueRow(t, i, now = false) {
  const acts = now ? "" : `<button class="ib" data-act="qremove" data-i="${i}" aria-label="Remove ${esc(t.title)} from the queue" title="Remove">${I.close}</button>
      <button class="ib" data-act="qjump" data-i="${i}" aria-label="Play ${esc(t.title)} now" title="Play now">${I.play}</button>`;
  return `<div class="row ${now ? "now" : ""}">
      ${t.thumb ? `<img src="${esc(t.thumb)}" alt="" loading="lazy">` : '<div class="ph"></div>'}
      <div class="t"><b>${esc(t.title)}</b><span>${esc(t.artist)}</span></div>
      <div class="al">${t.album_id ? `<a href="${albumHref(t.album_id)}">${esc(t.album || "")}</a>` : esc(t.album || "")}</div><div class="du">${fmt(t.duration)}</div><div class="ra">${acts}</div></div>`;
}

async function stopAll() {
  try {
    const r = await post("stop_all", {});
    toast(r.stopped.length ? `Stopped ${r.stopped.length} speaker${r.stopped.length === 1 ? "" : "s"} and cleared every queue` : "Cleared every queue (nothing was playing)");
    pollNow(true);
  } catch (e) { toast(e.message, true); }
}
function paintQueue() {
  const n = S.now, cur = n && n.current, q = (n && n.queue) || [], total = (n && n.queue_total) || 0;
  S.queueSig = queueSig();
  let html = "<h1>Queue</h1>";
  if (!S.player) html += '<div class="note">Pick a speaker in the player bar first.</div>';
  html += `<p><button class="btn" data-act="stopall" title="Stops every speaker that is playing SpotTube and empties every queue">Stop and clear all speakers</button></p>`;
  html += "<h2>Now playing</h2>";
  html += cur ? `<div class="rows">${queueRow(cur, 0, true)}</div>` : '<p class="muted">Nothing playing.</p>';
  html += `<div class="qhead"><h2>Up next${total ? ` <span class="muted">· ${total} song${total === 1 ? "" : "s"}</span>` : ""}</h2>${total ? '<button class="link" data-act="qclear">Clear queue</button>' : ""}</div>`;
  html += q.length ? `<div class="rows">${q.map((t, i) => queueRow(t, i)).join("")}</div>${total > q.length ? `<p class="muted">and ${total - q.length} more</p>` : ""}`
    : '<p class="muted">Nothing queued. Use + on any song, or press Play on an album or playlist to queue the rest of it.</p>';
  $("#view").innerHTML = html;
}
const queueSig = () => { const n = S.now; return JSON.stringify([n && n.current && n.current.title, n && n.queue_total, n && n.queue.map((t) => t.title + "|" + t.artist)]); };

/* ───────── player bar ───────── */
$("#bPrev").innerHTML = I.prev;
$("#bNext").innerHTML = I.next;
$("#bPlay").innerHTML = I.play;
$("#bQueue").innerHTML = I.queue;
$("#bStop").innerHTML = I.stop;

async function control(action, value) {
  if (!S.player) return toast("Pick a speaker first", true);
  try { await post("control", { entity_id: S.player, action, value }); pollNow(); }
  catch (e) { toast(e.message, true); }
}
$("#bPrev").onclick = () => control("prev");
$("#bNext").onclick = () => control("next");
$("#bPlay").onclick = () => control(S.now && S.now.state === "playing" ? "pause" : "play");
let volTimer;
$("#vol").oninput = (e) => { clearTimeout(volTimer); volTimer = setTimeout(() => control("volume", e.target.value / 100), 150); };
let lastArt = "";
function paintBar() {
  const n = S.now, c = n && n.current;
  syncVideo();
  syncBarHeart();
  $("#npTitle").textContent = c ? c.title : "Nothing playing";
  const next = n && n.queue && n.queue[0];
  const alb = c && c.album_id && c.album ? ` · <a class="npalb" href="${albumHref(c.album_id)}" title="Open album">${esc(c.album)}</a>` : "";
  $("#npArtist").innerHTML = c ? esc(c.artist) + alb + (next ? " · Next: " + esc(next.title) : "") : esc( S.player ? "Search or open your library to play" : "Pick a speaker, then play something");
  const qn = (n && n.queue_total) || 0;
  $("#bQueue").innerHTML = I.queue + (qn ? `<i class="badge">${qn > 99 ? "99+" : qn}</i>` : "");
  const art = $("#npArt");
  if (c && c.thumb) { if (art.getAttribute("src") !== c.thumb) art.src = c.thumb; art.hidden = false; } else art.hidden = true;
  const playing = n && n.state === "playing";
  $("#bPlay").innerHTML = playing ? I.pause : I.play;
  $("#bPrev").disabled = !(n && n.can_prev);
  const dur = c && c.duration, pos = n && n.position;
  $("#tNow").textContent = pos != null ? fmt(pos) : "0:00";
  $("#tEnd").textContent = dur ? fmt(dur) : "0:00";
  $("#fill").style.width = dur && pos != null ? Math.min(100, (pos / dur) * 100) + "%" : "0%";
  if (n && n.volume != null && document.activeElement !== $("#vol")) $("#vol").value = Math.round(n.volume * 100);
  if ((c && c.thumb || "") !== lastArt) { lastArt = (c && c.thumb) || ""; tint(lastArt); }
  updateNow();
  const sig = queueSig();
  if (sig !== S.navSig) { S.navSig = sig; renderNav(location.hash || "#/home"); if ((location.hash || "").startsWith("#/queue")) paintQueue(); }
}

/* The page glow follows the cover colour. Falls back to the default lime if the image can't be read. */
function tint(url) {
  const root = document.documentElement.style;
  if (!url) return root.setProperty("--glow", "221,255,71");
  const img = new Image();
  img.crossOrigin = "anonymous";
  img.onload = () => {
    try {
      const c = document.createElement("canvas"); c.width = c.height = 8;
      const x = c.getContext("2d"); x.drawImage(img, 0, 0, 8, 8);
      const d = x.getImageData(0, 0, 8, 8).data;
      let r = 0, g = 0, b = 0, n = 0;
      for (let i = 0; i < d.length; i += 4) {
        const m = Math.max(d[i], d[i + 1], d[i + 2]);
        if (m < 60) continue;                 // skip near-black pixels
        r += d[i]; g += d[i + 1]; b += d[i + 2]; n++;
      }
      if (n) root.setProperty("--glow", `${Math.round(r / n)},${Math.round(g / n)},${Math.round(b / n)}`);
    } catch { root.setProperty("--glow", "221,255,71"); }
  };
  img.onerror = () => root.setProperty("--glow", "221,255,71");
  img.src = url;
}

let polling = false;
async function pollNow(force = false) {
  if (!S.player || (polling && !force)) return;
  polling = true;
  try { S.now = await api("now?entity_id=" + encodeURIComponent(S.player)); S.nowAt = Date.now(); paintBar(); }
  catch { /* transient */ }
  finally { polling = false; }
}
setInterval(pollNow, 2000);

/* ───────── startup ───────── */
$("#searchForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = $("#q").value.trim();
  if (q) location.hash = "#/search/" + encodeURIComponent(q);
});
$("#player").addEventListener("change", (e) => {
  S.player = e.target.value; localStorage.setItem("player", S.player); S.now = null; paintBar(); pollNow();
});

async function loadPlayers() {
  try {
    const [ps, health] = await Promise.all([api("players"), api("health")]);
    const want = S.player || health.default_player || (ps[0] && ps[0].entity_id) || "";
    S.player = ps.some((p) => p.entity_id === want) ? want : (ps[0] && ps[0].entity_id) || "";
    $("#player").innerHTML = ps.map((p) => `<option value="${esc(p.entity_id)}" ${p.entity_id === S.player ? "selected" : ""}>${esc(p.name)}</option>`).join("")
      || '<option value="">No speakers found</option>';
    if (!health.base_url) toast("Set base_url in the app configuration before playing", true);
  } catch (e) { toast("Couldn't load speakers: " + e.message, true); }
}

window.addEventListener("hashchange", route);
(async () => {
  api("health").then((h) => { S.appVersion = h.version; renderNav(location.hash || "#/home"); }).catch(() => {});
  await Promise.all([loadPlayers(), refreshStatus()]);
  paintBar();
  route();
  pollNow();
})();

/* Shelf arrows + search-history clicks */
function shelfArrows(w) {
  const s = w.querySelector(".shelf");
  w.querySelector(".l").hidden = s.scrollLeft < 8;
  w.querySelector(".r").hidden = s.scrollLeft + s.clientWidth >= s.scrollWidth - 8;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest(".sh-btn");
  if (b) { const s = b.parentElement.querySelector(".shelf"); s.scrollBy({ left: b.dataset.dir * s.clientWidth * 0.85, behavior: "smooth" }); return; }
  const d = e.target.closest("[data-del]");
  if (d) { saveHistory(history().filter((x) => x !== d.dataset.del)); d.closest(".hrow").remove(); if (!history().length) viewSearch(""); return; }
  if (e.target.closest("#hClear")) { saveHistory([]); viewSearch(""); }
});
document.addEventListener("scroll", (e) => { const w = e.target.closest && e.target.closest(".shelfwrap"); if (w) shelfArrows(w); }, true);
new MutationObserver(() => document.querySelectorAll(".shelfwrap").forEach(shelfArrows)).observe($("#view"), { childList: true, subtree: true });
window.addEventListener("resize", () => document.querySelectorAll(".shelfwrap").forEach(shelfArrows));
$("#q").addEventListener("focus", () => { if (!$("#q").value && !(location.hash || "").startsWith("#/search") && history().length) location.hash = "#/search/"; });

/* ───────── Music video: shown muted here while the sound plays on the speaker ───────── */
const V = { auto: (() => { try { return localStorage.getItem("spottube.autofull") === "1"; } catch { return false; } })(), has: null, exited: false, open: (() => { try { return localStorage.getItem("spottube.video") === "1"; } catch { return false; } })(), key: null, vid: null, big: false, off: 0 };
$("#bVideo").innerHTML = I.video;
const offKey = () => "spottube.voff." + V.key;
const loadOff = () => { try { return parseFloat(localStorage.getItem(offKey())) || 0; } catch { return 0; } };
const latKey = () => "spottube.vlat." + (S.player || "");
const loadLat = () => { try { return parseFloat(localStorage.getItem(latKey())) || 0; } catch { return 0; } };
const sgn = (x) => (x >= 0 ? "+" : "") + x.toFixed(1) + "s";
/* Offsets: the add-on lines the song up with the video's own soundtrack (V.segs, per part of the song). What is left is
   your speaker's delay, which is the same for every song, so the −/+ buttons adjust that once per speaker. Without an
   automatic match they adjust this one song instead. */
function autoOff(pos) {
  if (!V.segs || !V.segs.length) return 0;
  let o = V.segs[0].offset;
  for (const s of V.segs) if (s.from <= pos) o = s.offset;
  return o;
}
const userOff = () => (V.segs ? V.lat : V.off);
function showOff() {
  $("#vOff").textContent = V.syncing ? "syncing…" : V.segs ? "auto " + sgn(V.lat) : sgn(V.off);
  $("#vOff").title = V.segs ? `Lined up automatically (video ${sgn(autoOff(0))}). − / + adjust for this speaker's delay.` : "Not lined up automatically. − / + move the video for this song.";
}

const onVideoPage = () => (location.hash || "").startsWith("#/video");
function viewVideo() {
  $("#view").innerHTML = '<h1>Video</h1><div class="empty" id="vEmpty">Play a song to watch its music video here.</div>' + autoBtn();
  syncVideo();
}
$("#vFull").innerHTML = '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>';
const fsElement = () => document.fullscreenElement || document.webkitFullscreenElement || null;
function exitFs() {
  try { const f = document.exitFullscreen || document.webkitExitFullscreen; const r = f && f.call(document); if (r && r.catch) r.catch(() => {}); } catch { /* old WebView */ }
}
function enterFs(el) {
  try {
    const f = el.requestFullscreen || el.webkitRequestFullscreen;
    if (!f) return toast("Full screen isn't available here", true);
    const r = f.call(el); if (r && r.catch) r.catch(() => toast("Full screen isn't available here", true));
  } catch { toast("Full screen isn't available here", true); }
}
$("#vFull").onclick = () => {
  const p = $("#vpanel");
  if (p.classList.contains("full") && !fsElement()) { V.exited = true; applyAuto(); if (!V.open && !onVideoPage()) syncVideo(); return; }  // leave the window-sized view
  if (fsElement()) exitFs(); else enterFs(p);
};
$("#vid").addEventListener("dblclick", () => $("#vFull").click());
$("#vPrev").innerHTML = I.prev; $("#vNext").innerHTML = I.next; $("#vPlay").innerHTML = I.play;
$("#vPrev").onclick = () => control("prev");
$("#vNext").onclick = () => control("next");
$("#vPlay").onclick = () => control(S.now && S.now.state === "playing" ? "pause" : "play");
/* In full screen the controls hide when the mouse is still. */
let vIdle;
const vWake = () => { const p = $("#vpanel"); p.classList.remove("idle"); clearTimeout(vIdle); if (fsElement() || p.classList.contains("full")) vIdle = setTimeout(() => p.classList.add("idle"), 3000); };
$("#vpanel").addEventListener("mousemove", vWake); $("#vpanel").addEventListener("touchstart", vWake, { passive: true });
const onFsChange = () => { vWake(); if (!fsElement()) $("#vpanel").classList.remove("idle"); syncVideo(); };
document.addEventListener("fullscreenchange", onFsChange); document.addEventListener("webkitfullscreenchange", onFsChange);

const onNowPage = () => (location.hash || "").startsWith("#/now");
function viewNow() {
  $("#view").innerHTML = `<div class="nowpage">
    <div class="ncover"><img id="nCover" alt="" hidden><div class="nph" id="nPh">${I.disc}</div></div>
    <div class="nbody">
      <h1 id="nTitle">Nothing playing</h1>
      <div class="nsub" id="nSub"></div>
      <div class="nprog"><span id="nNow">0:00</span><div class="track"><i id="nFill"></i></div><span id="nEnd">0:00</span></div>
      <div class="nctl">
        <button id="nLike" class="ib like" data-act="like" aria-label="Add to Liked Songs"></button>
        <button id="nPrev" class="ib" aria-label="Previous">${I.prev}</button>
        <button id="nPlay" class="ib big" aria-label="Play"></button>
        <button id="nNext" class="ib" aria-label="Next">${I.next}</button>
        <button id="nVideo" class="ib" aria-label="Music video">${I.video}</button>
      </div>
      <label class="nvol"><span class="sr">Volume</span><input id="nVol" type="range" min="0" max="100" value="40"></label>
      <p>${autoBtn()} <button class="btn" data-act="stopall">Stop and clear all speakers</button></p>
      <h2>Up next</h2><div id="nQueue"></div>
    </div></div>`;
  $("#nPrev").onclick = () => control("prev"); $("#nNext").onclick = () => control("next");
  $("#nPlay").onclick = () => control(S.now && S.now.state === "playing" ? "pause" : "play");
  $("#nVideo").onclick = () => { location.hash = "#/video"; };
  let t; $("#nVol").oninput = (e) => { clearTimeout(t); t = setTimeout(() => control("volume", e.target.value / 100), 150); };
  updateNow();
}
function updateNow() {
  if (!onNowPage() || !$("#nTitle")) return;
  const n = S.now, c = n && n.current, playing = n && n.state === "playing";
  $("#nTitle").textContent = c ? c.title : "Nothing playing";
  $("#nSub").innerHTML = c ? esc(c.artist) + (c.album_id && c.album ? ` · <a href="${albumHref(c.album_id)}">${esc(c.album)}</a>` : c.album ? " · " + esc(c.album) : "") : "Play something from Search or your library";
  const img = $("#nCover");
  if (c && c.thumb) { if (img.getAttribute("src") !== c.thumb) img.src = c.thumb; img.hidden = false; $("#nPh").hidden = true; } else { img.hidden = true; $("#nPh").hidden = false; }
  $("#nPlay").innerHTML = playing ? I.pause : I.play;
  $("#nPrev").disabled = !(n && n.can_prev);
  const dur = c && c.duration, pos = n && n.position;
  $("#nNow").textContent = pos != null ? fmt(pos) : "0:00"; $("#nEnd").textContent = dur ? fmt(dur) : "0:00";
  $("#nFill").style.width = dur && pos != null ? Math.min(100, (pos / dur) * 100) + "%" : "0%";
  if (n && n.volume != null && document.activeElement !== $("#nVol")) $("#nVol").value = Math.round(n.volume * 100);
  const like = $("#bLike"); $("#nLike").hidden = like.hidden; setLike($("#nLike"), like.classList.contains("on"));
  const q = (n && n.queue) || [];
  $("#nQueue").innerHTML = q.length ? q.slice(0, 8).map((t, i) => `<button class="nq" data-act="qjump" data-i="${i}"><b>${esc(t.title)}</b><span>${esc(t.artist)}</span></button>`).join("") : '<p class="muted">Nothing queued.</p>';
}
$(".np").addEventListener("click", (e) => { if (!e.target.closest("a,button")) location.hash = "#/now"; });

function setVideoOpen(on) {
  V.open = on;
  try { localStorage.setItem("spottube.video", on ? "1" : "0"); } catch { /* private mode */ }
  syncVideo();
}
$("#bVideo").onclick = () => setVideoOpen(!V.open);
$("#vClose").onclick = () => { V.exited = true; applyAuto(); setVideoOpen(false); };
$("#vSize").onclick = () => { V.big = !V.big; $("#vpanel").classList.toggle("big", V.big); };
const nudge = (d) => {
  const r = (x) => Math.round((x + d) * 10) / 10;
  try {
    if (V.segs) { V.lat = r(V.lat); localStorage.setItem(latKey(), V.lat); }
    else { V.off = r(V.off); localStorage.setItem(offKey(), V.off); }
  } catch { /* ignore */ }
  showOff(); videoTick(true);
};
async function loadSync(c, key) {
  V.segs = null; V.syncing = true; showOff();
  try {
    const r = await api(`video/sync?song=${encodeURIComponent(c.id)}&video=${encodeURIComponent(V.vid)}`);
    if (V.key !== key) return;
    V.segs = r.ok && r.segments && r.segments.length ? r.segments : null;
    V.lat = loadLat();
  } catch { if (V.key !== key) return; V.segs = null; }
  V.syncing = false; showOff(); videoTick(true);
}
$("#vSyncM").onclick = () => nudge(-0.5);
$("#vSyncP").onclick = () => nudge(0.5);

/* A message over a dark screen with the song's cover, so the panel is never blank. */
/* No music video: an equaliser drawn from the song's own audio (analysed by the add-on, drawn from the speaker's position). */
const vizMode = () => { try { return localStorage.getItem("spottube.viz") === "scope" ? "scope" : "bars"; } catch { return "bars"; } };
function setVizMode(m) {
  try { localStorage.setItem("spottube.viz", m); } catch { /* not saved */ }
  paintVizMode();
}
function paintVizMode() {
  const m = vizMode(), n = $("#vNone");
  n.classList.toggle("scope", m === "scope");
  document.querySelectorAll("[data-viz]").forEach((b) => { b.setAttribute("aria-pressed", b.dataset.viz === m); b.classList.toggle("on", b.dataset.viz === m); });
}
function vEq(c, key) {
  const n = $("#vNone"); n.hidden = false; n.textContent = "";
  if (c && c.thumb) { const img = document.createElement("img"); img.src = c.thumb; img.alt = ""; n.append(img); }
  const cv = document.createElement("canvas"); cv.id = "vEq"; cv.setAttribute("aria-hidden", "true"); n.append(cv);
  const d = document.createElement("div"); d.className = "vcap"; d.textContent = "No music video for this song"; n.append(d);
  const sw = document.createElement("div"); sw.className = "vmode"; sw.setAttribute("role", "group"); sw.setAttribute("aria-label", "Visualiser");
  for (const [m, label] of [["bars", "Equaliser"], ["scope", "Soundscope"]]) {
    const b = document.createElement("button"); b.className = "ib txt"; b.dataset.viz = m; b.textContent = label; b.onclick = () => setVizMode(m); sw.append(b);
  }
  n.append(sw); paintVizMode();
  cv.onclick = () => setVizMode(vizMode() === "bars" ? "scope" : "bars");  // a tap on the picture switches too
  V.eq = { key, data: null, fps: 20, bands: 32, lvl: new Float32Array(48), peak: new Float32Array(48), failed: false, run: false };
  const eq = V.eq;
  api("viz/" + encodeURIComponent(c.id)).then((j) => {
    if (V.eq !== eq) return;
    const bin = atob(j.data), a = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) a[i] = bin.charCodeAt(i);
    eq.data = a; eq.fps = j.fps; eq.bands = j.bands;
  }).catch(() => { if (V.eq === eq) eq.failed = true; });  // no data: a gentle animation instead of silence
  eqStart();
}
/* "Soundscope": a kaleidoscope in the spirit of the old PlayStation CD player's visualiser: mirrored, spinning shapes
   that grow with the music and leave fading trails. Bass drives the size and spin, the highs drive the colour. */
function drawScope(g, w, h, eq, N, playing, t) {
  const lvl = eq.lvl, avg = (a, b) => { let x = 0; for (let i = a; i < b; i++) x += lvl[i]; return x / Math.max(1, b - a); };
  const bass = Math.min(1, avg(0, Math.round(N * 0.2)) * 1.3), mid = Math.min(1, avg(Math.round(N * 0.2), Math.round(N * 0.6)) * 1.3), high = Math.min(1, avg(Math.round(N * 0.6), N) * 1.4);
  const kick = Math.max(0, bass - (eq.prevBass || 0));  // a sudden rise in the bass = a beat
  eq.prevBass = bass;
  eq.rot = (eq.rot || 0) + 0.007 + bass * 0.06 + kick * 0.15;
  eq.rot2 = (eq.rot2 || 0) - 0.005 - mid * 0.045;
  eq.zoom = (eq.zoom || 1) + ((1 + bass * 0.3 + kick * 0.5) - (eq.zoom || 1)) * 0.3;
  eq.hue = ((eq.hue || 200) + 0.5 + high * 6 + kick * 25) % 360;
  eq.rings = (eq.rings || []).filter((r) => r.a > 0.03);
  if (playing && kick > 0.12) eq.rings.push({ r: 0.05, a: 0.9 });
  g.globalCompositeOperation = "source-over";
  g.fillStyle = `rgba(0,0,0,${playing ? 0.26 : 0.35})`; g.fillRect(0, 0, w, h);   // fading trails
  const R = Math.min(w, h) * 0.64 * eq.zoom;
  g.save(); g.translate(w / 2, h / 2); g.globalCompositeOperation = "lighter"; g.lineJoin = "round"; g.lineCap = "round";
  // beat rings spreading outwards
  for (const ring of eq.rings) {
    g.beginPath(); g.arc(0, 0, R * ring.r, 0, Math.PI * 2);
    g.strokeStyle = `hsla(${(eq.hue + 150) % 360},90%,62%,${ring.a})`; g.lineWidth = Math.max(2, w * 0.004 * ring.a * 2); g.stroke();
    ring.r += 0.03 + kick * 0.05; ring.a *= 0.93;
  }
  // two layers: a big one and a smaller, faster one turning the other way
  const layers = [{ K: 8, rot: eq.rot, scale: 1, hue: 0, from: 0 }, { K: 12, rot: eq.rot2, scale: 0.55, hue: 120, from: 4 }];
  const M = 16;
  for (const L of layers) {
    const wedge = Math.PI / L.K;
    for (let k = 0; k < L.K * 2; k++) {
      g.save(); g.rotate(L.rot + (k >> 1) * wedge * 2); if (k & 1) g.scale(1, -1);   // every second slice is a mirror image
      g.beginPath();
      const pt = (j) => {
        const f = j / M, v = Math.min(1, lvl[Math.min(N - 1, Math.floor(f * (N - 1)))] * 1.35);
        const r = R * L.scale * (0.08 + 0.9 * v * (0.5 + 0.5 * f)) * (1 + 0.12 * Math.sin(t * 4 + f * 9 + L.hue) * mid);
        const a = f * wedge + Math.sin(t * 1.2 + f * 4 + L.hue) * (0.04 + 0.1 * mid);
        return [Math.cos(a) * r, Math.sin(a) * r, v, f];
      };
      for (let j = 0; j <= M; j++) { const [x, y] = pt(j); j ? g.lineTo(x, y) : g.moveTo(0, 0); if (j) g.lineTo(x, y); }
      g.closePath();
      g.strokeStyle = `hsla(${(eq.hue + L.hue) % 360},90%,${50 + 12 * mid}%,${0.35 + 0.4 * mid})`; g.lineWidth = Math.max(1.5, w * 0.0025); g.stroke();
      g.fillStyle = `hsla(${(eq.hue + L.hue + 40) % 360},85%,50%,${0.03 + 0.09 * bass})`; g.fill();
      for (let j = 2 + (L.from % 3); j <= M; j += 3) {   // beads riding the petal
        const [x, y, v, f] = pt(j);
        g.fillStyle = `hsla(${(eq.hue + L.hue + f * 120) % 360},95%,${52 + 10 * v}%,${0.3 + 0.4 * v})`;
        g.beginPath(); g.arc(x, y, Math.max(1.5, R * 0.006 * L.scale * (1 + 2.5 * v)), 0, Math.PI * 2); g.fill();
      }
      g.restore();
    }
  }
  g.beginPath(); g.arc(0, 0, R * (0.05 + 0.18 * bass), 0, Math.PI * 2);
  g.strokeStyle = `hsla(${(eq.hue + 180) % 360},90%,65%,${0.4 + 0.5 * bass})`; g.lineWidth = Math.max(1.5, w * 0.004); g.stroke();
  g.restore(); g.globalCompositeOperation = "source-over";
}
function eqStart() {
  const eq = V.eq;
  if (!eq || eq.run || V.has !== false || V.key !== eq.key) return;
  eq.run = true;
  const accent = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() || "#ddff47";
  let skip = false;
  const frame = () => {
    if (coarse && (skip = !skip)) { requestAnimationFrame(frame); return; }   // about 30 pictures a second on a tablet
    const cv = $("#vEq"), n = S.now, panel = $("#vpanel");
    if (V.eq !== eq || V.has !== false || !cv || $("#vNone").hidden || panel.hidden) { eq.run = false; return; }
    // The picture is drawn at a modest size and stretched by the browser: a full-resolution canvas can overwhelm a tablet's graphics memory.
    const big = Math.max(cv.clientWidth, cv.clientHeight), dpr = Math.min(window.devicePixelRatio || 1, coarse ? 1 : 2) * Math.min(1, (coarse ? 900 : 1600) / Math.max(1, big));
    const w = Math.max(60, Math.round(cv.clientWidth * dpr)), h = Math.max(40, Math.round(cv.clientHeight * dpr));
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    const g = cv.getContext("2d"), mode = vizMode();
    if (eq.mode !== mode) { g.clearRect(0, 0, w, h); eq.mode = mode; }
    if (mode === "bars") g.clearRect(0, 0, w, h);
    const playing = n && n.state === "playing";
    const song = n ? (n.position || 0) + (playing ? (Date.now() - (S.nowAt || Date.now())) / 1000 : 0) : 0;
    const N = mode === "scope" ? eq.bands : Math.min(eq.bands, w / dpr < 420 ? 24 : 32), t = performance.now() / 1000;
    for (let i = 0; i < N; i++) {
      let target = 0;
      if (playing) {
        if (eq.data) {
          const f = Math.floor(song * eq.fps), b = Math.floor((i * eq.bands) / N);
          const v0 = eq.data[f * eq.bands + b], v1 = eq.data[(f + 1) * eq.bands + b];
          target = ((v0 === undefined ? 0 : v0) * 0.6 + (v1 === undefined ? v0 || 0 : v1) * 0.4) / 255;
        } else if (eq.failed) target = 0.3 + 0.28 * Math.sin(t * 3 + i * 0.7) * Math.sin(t * 1.3 + i * 0.25);
      }
      eq.lvl[i] += (target - eq.lvl[i]) * (target > eq.lvl[i] ? 0.6 : 0.14);
      eq.peak[i] = Math.max(eq.lvl[i], eq.peak[i] - 0.006);
    }
    if (mode === "scope") { drawScope(g, w, h, eq, N, playing, t); requestAnimationFrame(frame); return; }
    const gap = Math.max(3, w * 0.006), bw = (w - gap * (N - 1)) / N, r = Math.min(bw / 2, 8 * dpr);
    g.fillStyle = accent;
    for (let i = 0; i < N; i++) {
      const x = i * (bw + gap), bh = Math.max(r * 2, eq.lvl[i] * h * 0.92);
      g.globalAlpha = 0.45 + 0.55 * eq.lvl[i];
      g.beginPath(); g.roundRect ? g.roundRect(x, h - bh, bw, bh, r) : g.rect(x, h - bh, bw, bh); g.fill();
      g.globalAlpha = 0.9;
      g.fillRect(x, h - Math.max(bh + 6 * dpr, eq.peak[i] * h * 0.92 + 6 * dpr), bw, Math.max(2, 3 * dpr));
    }
    g.globalAlpha = 1;
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}
setInterval(eqStart, 500);  // picks the drawing up again after the panel was hidden and shown

function vNote(c, text) {
  const n = $("#vNone"); n.hidden = false; n.textContent = "";
  if (c && c.thumb) { const img = document.createElement("img"); img.src = c.thumb; img.alt = ""; n.append(img); }
  const d = document.createElement("div"); d.textContent = text; n.append(d);
}
async function syncVideo() {
  try { await syncVideoInner(); } catch (e) { console.error("video sync", e); }
}
async function syncVideoInner() {
  const panel = $("#vpanel"), vid = $("#vid"), c = S.now && S.now.current;
  const page = onVideoPage();
  $("#bVideo").setAttribute("aria-pressed", V.open);
  $("#bVideo").classList.toggle("on", V.open);
  panel.classList.toggle("page", page);
  const want = V.open || page || fsElement() === panel || (V.auto && V.has !== null && !V.exited);  // never hide the element that is full screen
  panel.hidden = !(want && c);
  $("#vAuto").setAttribute("aria-pressed", V.auto); $("#vAuto").classList.toggle("on", V.auto);
  const e = $("#vEmpty"); if (e) e.hidden = !!c;
  if (panel.hidden || !c) { vid.pause(); if (!(V.auto && c && !V.exited)) return; }  // auto mode still looks the video up while hidden
  const n = S.now, playing = n.state === "playing", dur = c.duration, pos = n.position;
  $("#vPlay").innerHTML = playing ? I.pause : I.play;
  $("#vPlay").setAttribute("aria-label", playing ? "Pause" : "Play");
  $("#vPrev").disabled = !n.can_prev;
  $("#vNow").textContent = pos != null ? fmt(pos) : "0:00";
  $("#vEnd").textContent = dur ? fmt(dur) : "0:00";
  $("#vFill").style.width = dur && pos != null ? Math.min(100, (pos / dur) * 100) + "%" : "0%";
  const key = c.id || c.title + c.artist;
  if (V.key === key) return;
  V.eq = null; V.triedFull = false; V.key = key; V.vid = null; V.off = loadOff(); V.segs = null; V.syncing = false; V.lat = loadLat(); showOff(); V.has = null; V.exited = false; applyAuto();
  $("#vTitle").textContent = c.title + " · " + c.artist;
  clearTimeout(V.dog);
  vid.pause(); vid.hidden = true;  // the old picture goes away; a new source replaces it only once one is found
  vNote(c, "Looking for the music video…");
  try {
    const q = new URLSearchParams({ id: c.id, title: c.title, artist: c.artist });
    if (c.duration) q.set("duration", c.duration);
    const info = await api("video/info?" + q);
    if (V.key !== key) return;
    if (!info.video_id) { V.has = false; vEq(c, key); applyAuto(); syncVideo(); return; }
    V.vid = info.video_id; V.lite = vq() === "sd"; V.has = true; V.segs = null; V.lat = loadLat();
    loadVideo(vid); applyAuto(); syncVideo();
    loadSync(c, key);
  } catch (e) { if (V.key === key) { vNote(c, "Couldn't load the video (" + e.message + ")"); V.has = false; applyAuto(); syncVideo(); } }
}

/* Auto full screen: a window-sized view when the song has a video (needs no tap, unlike the browser's own full screen),
   and it closes again when the song has none. The browser's own full screen (started by a tap) stays up and shows the cover when a song has no video:
   leaving it from code leaves some Android WebViews on a frozen white screen. */
function applyAuto() {
  const p = $("#vpanel");
  if (!V.auto) { p.classList.remove("full"); return; }
  const full = V.has !== null && !V.exited;  // a song without a video gets the equaliser, so the view stays up
  p.classList.toggle("full", full);
  vWake();
}
const coarse = matchMedia("(pointer:coarse)").matches;
const vq = () => { try { const x = localStorage.getItem("spottube.vq"); if (x === "sd" || x === "hd") return x; } catch { /* private mode */ } return coarse ? "sd" : "hd"; };  // tablets default to the lighter picture
function paintQual() { const b = $("#vQual"); b.textContent = vq() === "sd" ? "SD" : "HD"; b.title = vq() === "sd" ? "480p: easy on a tablet. Tap for HD (up to 720p)" : "Up to 720p. Tap for SD (480p, easier on a tablet)"; }
$("#vQual").onclick = () => {
  try { localStorage.setItem("spottube.vq", vq() === "sd" ? "hd" : "sd"); } catch { /* not saved */ }
  paintQual(); toast(vq() === "sd" ? "Video quality: SD (480p)" : "Video quality: HD (up to 720p)");
  if (V.vid) { V.lite = vq() === "sd"; V.triedFull = false; loadVideo($("#vid")); }
};
paintQual();
$("#vAuto").onclick = () => {
  V.auto = !V.auto; V.exited = false;
  try { localStorage.setItem("spottube.autofull", V.auto ? "1" : "0"); } catch { /* private mode */ }
  applyAuto(); syncVideo(); paintAutoBtns();
  toast(V.auto ? "Auto full screen on" : "Auto full screen off");
};
const autoBtn = () => `<button class="btn autofull" data-act="autofull" aria-pressed="${V.auto}">Auto full screen video: ${V.auto ? "on" : "off"}</button>`;
function paintAutoBtns() { document.querySelectorAll(".autofull").forEach((b) => { b.setAttribute("aria-pressed", V.auto); b.classList.toggle("pri", V.auto); b.textContent = "Auto full screen video: " + (V.auto ? "on" : "off"); }); }
function loadVideo(vid) {
  const msg = $("#vNone"), key = V.key;
  msg.hidden = true; vid.hidden = false;
  vid.src = new URL("api/video/" + V.vid + (V.lite ? "?lite=1" : ""), document.baseURI).href;
  vid.load();
  clearTimeout(V.dog);
  // A slow start is not a failure: the add-on has to look the stream up first. Keep waiting while the browser is still loading;
  // switch to the smaller picture only if nothing at all (not even the video's header) arrived, and say so only after a long wait.
  const t0 = Date.now();
  const tick = () => {
    if (V.key !== key || V.vid == null) return;
    if (vid.readyState >= 3 || (vid.readyState >= 2 && vid.paused)) { setBuf(false); return; }
    const waited = (Date.now() - t0) / 1000;
    if (vid.readyState === 0 && waited >= 12 && !V.lite) { V.lite = true; loadVideo(vid); return; }
    if (waited >= 60 && !vid.error) { vMsg(`The video isn't loading (network ${vid.networkState}, ready ${vid.readyState}).`); return; }
    setBuf(waited >= 2);
    V.dog = setTimeout(tick, 1500);
  };
  V.dog = setTimeout(tick, 1500);
}
function setBuf(on) {
  const t = $("#vTitle"), c = S.now && S.now.current; if (!t || !c) return;
  const base = c.title + " · " + c.artist, want = on ? base + " · loading video…" : base;
  if (t.textContent !== want) t.textContent = want;
}
function vMsg(text, tap) {
  const msg = $("#vNone");
  msg.hidden = false; msg.textContent = text;
  if (tap) {
    const b = document.createElement("button"); b.className = "btn pri"; b.textContent = "Tap to start the video";
    b.onclick = () => { msg.hidden = true; $("#vid").hidden = false; $("#vid").play().catch(() => {}); videoTick(true); };
    msg.append(document.createElement("br"), b);
  }
}
$("#vid").addEventListener("error", () => {
  const v = $("#vid"), code = v.error && v.error.code;
  if (!V.vid) return;
  if (!V.lite) { V.lite = true; loadVideo(v); return; }  // try the smaller picture once
  if (!V.triedFull) { V.triedFull = true; V.lite = false; loadVideo(v); return; }  // ...and the normal one again, if the small one failed
  v.hidden = true;
  vMsg(`This device couldn't play the video (error ${code || "?"}${code === 4 ? ": format not supported" : ""}).`);
});
const vReady = () => { clearTimeout(V.dog); setBuf(false); if (V.has === true && V.vid) { $("#vNone").hidden = true; $("#vid").hidden = false; } };  // a late start clears any "isn't loading" text
$("#vid").addEventListener("playing", vReady);
$("#vid").addEventListener("canplay", vReady);

/* Keeps the picture on the speaker's position (the add-on polls it every 2 s; we run it forward between polls). */
function videoTick(force) {
  const vid = $("#vid"), n = S.now;
  if ($("#vpanel").hidden || !V.vid || !n || !n.current || vid.readyState < 1) return;
  const playing = n.state === "playing";
  const song = (n.position || 0) + (playing ? (Date.now() - (S.nowAt || Date.now())) / 1000 : 0);
  const target = Math.max(0, song + autoOff(song) + userOff());
  const drift = vid.currentTime - target;   // + = the picture is ahead
  if (Math.abs(drift) > (playing ? 0.8 : 0.3) || force) { vid.currentTime = target; vid.playbackRate = 1; }
  else if (playing && Math.abs(drift) > 0.08) vid.playbackRate = drift > 0 ? 0.94 : 1.06;   // small drift: ease back instead of jumping
  else if (vid.playbackRate !== 1) vid.playbackRate = 1;
  if (playing && vid.paused) vid.play().catch((e) => { if (e && e.name === "NotAllowedError" && $("#vNone").hidden) vMsg("The browser needs a tap to start video.", true); });
  else if (!playing && !vid.paused) vid.pause();
}
setInterval(() => videoTick(false), 300);
$("#vid").addEventListener("loadedmetadata", () => videoTick(true));
