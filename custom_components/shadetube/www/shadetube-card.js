/* ShadeTube Lovelace card. Config:  type: custom:shadetube-card / entity: media_player.shadetube */
class ShadeTubeCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) throw new Error("Set 'entity' to your ShadeTube media player");
    this._config = config;
    if (this._root) return;
    this._root = this.attachShadow({ mode: "open" });
    this._root.innerHTML = `
      <style>
        ha-card{padding:16px;display:grid;gap:12px}
        .now{display:flex;gap:12px;align-items:center}
        .now img{width:64px;height:64px;border-radius:8px;object-fit:cover;background:var(--divider-color)}
        .now .t{flex:1;min-width:0}
        .now b,.now span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .now span{color:var(--secondary-text-color);font-size:.9em}
        .ctl{display:flex;gap:4px}
        .ctl ha-icon-button{--mdc-icon-button-size:44px}
        form{display:flex;gap:8px}
        input{flex:1;padding:10px;border-radius:8px;border:1px solid var(--divider-color);
              background:var(--card-background-color);color:var(--primary-text-color);font:inherit}
        button{border:0;border-radius:8px;padding:0 14px;background:var(--primary-color);
               color:var(--text-primary-color,#fff);font:inherit;cursor:pointer}
        .r{display:flex;gap:10px;align-items:center;padding:6px 0;border-top:1px solid var(--divider-color)}
        .r img{width:40px;height:40px;border-radius:6px;object-fit:cover}
        .r .t{flex:1;min-width:0}
        .r b,.r span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .r span{color:var(--secondary-text-color);font-size:.85em}
        .r button{padding:6px 10px;background:transparent;color:var(--primary-color);border:1px solid var(--primary-color)}
        .msg{color:var(--secondary-text-color);font-size:.9em}
      </style>
      <ha-card>
        <div class="now">
          <img id="art" alt=""><div class="t"><b id="title">Nothing playing</b><span id="artist"></span></div>
          <div class="ctl">
            <ha-icon-button id="prev"><ha-icon icon="mdi:skip-previous"></ha-icon></ha-icon-button>
            <ha-icon-button id="pp"><ha-icon id="ppi" icon="mdi:play-pause"></ha-icon></ha-icon-button>
            <ha-icon-button id="next"><ha-icon icon="mdi:skip-next"></ha-icon></ha-icon-button>
          </div>
        </div>
        <form id="f"><input id="q" type="search" placeholder="Search YouTube Music"><button>Search</button></form>
        <div class="msg" id="msg"></div>
        <div id="res"></div>
      </ha-card>`;
    const $ = (s) => this._root.querySelector(s);
    const svc = (s, d = {}) => this._hass.callService("media_player", s, { entity_id: this._config.entity, ...d });
    $("#prev").onclick = () => svc("media_previous_track");
    $("#next").onclick = () => svc("media_next_track");
    $("#pp").onclick = () => svc("media_play_pause");
    $("#f").onsubmit = async (e) => {
      e.preventDefault();
      const q = $("#q").value.trim(); if (!q) return;
      $("#msg").textContent = "Searching…";
      try {
        const out = await this._hass.connection.sendMessagePromise({
          type: "call_service", domain: "shadetube", service: "search",
          service_data: { query: q }, return_response: true });
        this._results = out.response.results; $("#msg").textContent = this._results.length ? "" : "Nothing found.";
        this._renderResults();
      } catch (err) { $("#msg").textContent = "Search failed: " + (err.message || err); }
    };
    $("#res").onclick = (e) => {
      const b = e.target.closest("button[data-i]"); if (!b) return;
      const r = this._results[+b.dataset.i];
      svc("play_media", {
        media_content_id: "ytm:" + r.id, media_content_type: "music",
        enqueue: b.dataset.mode === "add" ? "add" : "play",
        extra: { title: r.title, artist: r.artist, album: r.album, duration: r.duration, thumb: r.thumb } });
      $("#msg").textContent = (b.dataset.mode === "add" ? "Queued: " : "Playing: ") + r.title;
    };
  }
  _renderResults() {
    const esc = (s) => (s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    this._root.querySelector("#res").innerHTML = this._results.map((r, i) => `
      <div class="r"><img src="${r.thumb || ""}" alt="">
        <div class="t"><b>${esc(r.title)}</b><span>${esc(r.artist)}</span></div>
        <button data-i="${i}" data-mode="play">Play</button>
        <button data-i="${i}" data-mode="add">Queue</button></div>`).join("");
  }
  set hass(hass) {
    this._hass = hass;
    const s = hass.states[this._config.entity]; if (!s) return;
    const a = s.attributes, $ = (q) => this._root.querySelector(q);
    $("#title").textContent = a.media_title || "Nothing playing";
    $("#artist").textContent = a.media_artist || (a.queue && a.queue.length ? a.queue.length + " queued" : "");
    $("#art").src = a.entity_picture || a.media_image_url || "";
    $("#ppi").setAttribute("icon", s.state === "playing" ? "mdi:pause" : "mdi:play");
  }
  getCardSize() { return 4; }
  static getStubConfig() { return { entity: "media_player.shadetube" }; }
}
customElements.define("shadetube-card", ShadeTubeCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "shadetube-card", name: "ShadeTube", description: "Search and play YouTube Music on your speakers" });
