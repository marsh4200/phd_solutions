/* PHD Matrix card for Home Assistant.
 * Loaded automatically by the PHD Solutions integration.
 * Usage:  type: custom:phd-matrix-card
 * Options: entry (config entry ID, only needed with more than one matrix), title.
 */

const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);

const TV_ORDER = ["tv_on", "tv_off", "tv_vol_down", "tv_vol_up", "tv_mute", "tv_active"];
const SRC_ORDER = ["src_menu", "src_prev", "src_rew", "src_play", "src_pause", "src_stop", "src_ff", "src_next"];
const SRC_ICON_ONLY = new Set(["src_prev", "src_rew", "src_play", "src_pause", "src_stop", "src_ff", "src_next"]);

class PhdMatrixCard extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    this._sel = this._sel || 1;
    this._sig = null;
    if (this._hass) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const model = this._model();
    const sig = JSON.stringify([model.sig, this._sel]);
    if (sig === this._sig) return;
    this._sig = sig;
    this._render(model);
  }

  getCardSize() {
    return 14;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  static getStubConfig() {
    return {};
  }

  // ---- Gather entities by the roles the integration tags them with ----

  _model() {
    const hass = this._hass;
    const all = Object.values(hass.states).filter((s) => s.attributes && s.attributes.phd_entry);
    const entry = this._config.entry || (all[0] && all[0].attributes.phd_entry);
    const mine = all.filter((s) => s.attributes.phd_entry === entry);
    const m = { entry, outputs: [], perOut: {}, presets: [], sig: [] };

    for (const s of mine) {
      const a = s.attributes;
      m.sig.push([s.entity_id, s.state, a.active, a.input_connected, a.matrix_power, a.friendly_name, a.input_number]);
      const o = a.output;
      const bucket = o ? (m.perOut[o] = m.perOut[o] || { routes: [], tv: {}, src: {}, serial: [] }) : null;
      switch (a.phd_role) {
        case "output": m.outputs.push(s); bucket.player = s; break;
        case "route": bucket.routes.push(s); break;
        case "cec_tv": bucket.tv[a.cec_key] = s; break;
        case "cec_source": bucket.src[a.cec_key] = s; break;
        case "serial": bucket.serial.push(s); break;
        case "stream": bucket.stream = s; break;
        case "scaler": bucket.scaler = s; break;
        case "screen_link": bucket.link = s; break;
        case "power_on": m.powerOn = s; break;
        case "power_off": m.powerOff = s; break;
        case "lock": m.lock = s; break;
        case "beep": m.beep = s; break;
        case "preset": m.presets.push(s); break;
        case "all_outputs": m.all = s; break;
      }
    }
    m.outputs.sort((a, b) => a.attributes.output - b.attributes.output);
    m.presets.sort((a, b) => a.attributes.preset - b.attributes.preset);
    for (const b of Object.values(m.perOut)) b.routes.sort((x, y) => x.attributes.input - y.attributes.input);
    m.sig.sort();
    return m;
  }

  // ---- Actions ----

  _call(domain, service, data) {
    this._hass.callService(domain, service, data).catch((err) => this._toast(err.message || String(err)));
  }

  _toast(message) {
    this.dispatchEvent(new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true }));
  }

  _onClick(ev) {
    const el = ev.target.closest("[data-act]");
    if (el) {
      ev.stopPropagation();
      const { act, eid } = el.dataset;
      if (act === "press") this._call("button", "press", { entity_id: eid });
      if (act === "toggle") {
        const on = this._hass.states[eid] && this._hass.states[eid].state === "on";
        this._call("switch", on ? "turn_off" : "turn_on", { entity_id: eid });
      }
      if (act === "more") this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: eid }, bubbles: true, composed: true }));
      return;
    }
    const card = ev.target.closest("[data-out]");
    if (card) {
      this._sel = Number(card.dataset.out);
      this._sig = null;
      this.hass = this._hass;
    }
  }

  _onChange(ev) {
    const el = ev.target.closest("select[data-eid]");
    if (el) this._call("select", "select_option", { entity_id: el.dataset.eid, option: el.value });
  }

  // ---- Drawing ----

  _short(state, prefix) {
    const name = state.attributes.friendly_name || state.entity_id;
    return prefix && name.startsWith(prefix + " ") ? name.slice(prefix.length + 1) : name;
  }

  _btn(state, label, icon, extra = "") {
    if (!state) return "";
    const dis = state.state === "unavailable" ? " disabled" : "";
    return `<button class="b ${extra}" data-act="press" data-eid="${esc(state.entity_id)}" title="${esc(label)}"${dis}>${
      icon ? `<ha-icon icon="${esc(icon)}"></ha-icon>` : ""}${label ? `<span>${esc(label)}</span>` : ""}</button>`;
  }

  _render(model) {
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("click", (e) => this._onClick(e));
      this.shadowRoot.addEventListener("change", (e) => this._onChange(e));
    }
    const m = model || this._model();

    if (!m.outputs.length) {
      this.shadowRoot.innerHTML = `${STYLE}<ha-card><div class="empty">No PHD Solutions matrix found. Add the integration under Settings → Devices &amp; services.</div></ha-card>`;
      return;
    }

    const offline = m.outputs[0].state === "unavailable";
    const power = m.powerOn ? m.powerOn.attributes.matrix_power : null;
    const host = m.powerOn ? m.powerOn.attributes.host : "";
    const status = offline ? "Not responding" : power === false ? "Standby" : "On";
    const title = this._config.title || "PHD Matrix";
    if (!m.perOut[this._sel]) this._sel = m.outputs[0].attributes.output;

    const pill = (state, label, icon) =>
      state ? `<button class="b pill ${state.state === "on" ? "on" : ""}" data-act="toggle" data-eid="${esc(state.entity_id)}"><ha-icon icon="${icon}"></ha-icon><span>${label}</span></button>` : "";

    const head = `
      <div class="box head">
        <div class="row">
          <ha-icon class="big" icon="mdi:video-switch"></ha-icon>
          <div class="grow"><div class="t">${esc(title)}</div><div class="s ${offline ? "bad" : ""}">${status}${host ? " · " + esc(host) : ""}</div></div>
          <div class="row">${this._btn(m.powerOn, "On", "mdi:power")}${this._btn(m.powerOff, "Off", "mdi:power-off")}${pill(m.lock, "Panel lock", "mdi:lock")}${pill(m.beep, "Beep", "mdi:volume-high")}</div>
        </div>
        ${m.presets.length || m.all ? `<div class="row gap">${
          m.presets.length ? `<span class="lbl">Presets</span>${m.presets.map((p) => this._btn(p, this._short(p, "PHD Matrix"), "mdi:play-box-multiple")).join("")}` : ""}
          ${m.all ? `<span class="lbl push">All outputs</span><select data-eid="${esc(m.all.entity_id)}">${m.all.attributes.options.map((o) => `<option ${o === m.all.state ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>` : ""}
        </div>` : ""}
      </div>`;

    const cards = m.outputs.map((p) => {
      const o = p.attributes.output;
      const b = m.perOut[o];
      const name = p.attributes.friendly_name;
      const off = p.state === "off";
      const link = b.link ? b.link.state : null;
      const sub = offline ? "Unavailable" : off ? (power === false ? "Standby" : "Stream off") : p.attributes.source ? `Watching ${esc(p.attributes.source)}` : "Input unknown";
      const ins = b.routes.map((r) => {
        const a = r.attributes;
        const cls = `${a.active && !off ? "on" : ""} ${a.input_connected === false ? "nc" : ""}`;
        return `<button class="b in ${cls}" data-act="press" data-eid="${esc(r.entity_id)}" title="${esc(a.input_name)}${a.input_connected === false ? " (nothing connected)" : ""}"${offline ? " disabled" : ""}><span>${esc(a.input_name)}</span></button>`;
      }).join("");
      return `
        <div class="box out ${o === this._sel ? "sel" : ""}" data-out="${o}">
          <div class="row">
            <ha-icon class="big" icon="mdi:television"></ha-icon>
            <div class="grow"><div class="t">${esc(name)}</div><div class="s">${sub}</div></div>
            ${link ? `<span class="dot ${link === "on" ? "ok" : "no"}" title="${link === "on" ? "Screen connected" : "No screen connected"}"></span>` : ""}
          </div>
          <div class="ins">${ins}</div>
        </div>`;
    }).join("");

    const sp = m.outputs.find((p) => p.attributes.output === this._sel);
    const sb = m.perOut[this._sel];
    const sname = sp.attributes.friendly_name;
    const tv = TV_ORDER.map((k) => sb.tv[k] && this._btn(sb.tv[k], sb.tv[k].attributes.label, sb.tv[k].attributes.icon)).join("");
    const src = SRC_ORDER.map((k) => sb.src[k] && this._btn(sb.src[k], SRC_ICON_ONLY.has(k) ? "" : sb.src[k].attributes.label.replace(/^Source (.)/, (_, c) => c.toUpperCase()), sb.src[k].attributes.icon)).join("");
    const serial = sb.serial.map((c) => this._btn(c, this._short(c, sname), "mdi:console-line")).join("");
    const scaler = sb.scaler
      ? `<select data-eid="${esc(sb.scaler.entity_id)}">${sb.scaler.attributes.options.map((o) => `<option ${o === sb.scaler.state ? "selected" : ""}>${esc(o)}</option>`).join("")}${
          !sb.scaler.attributes.options.includes(sb.scaler.state) ? `<option selected disabled>Unknown</option>` : ""}</select>`
      : "";

    const detail = `
      <div class="box">
        <div class="row"><ha-icon class="big" icon="mdi:television"></ha-icon>
          <div class="grow"><div class="t">${esc(sname)}</div><div class="s">Output ${this._sel}</div></div>
          <button class="b" data-act="more" data-eid="${esc(sp.entity_id)}"><ha-icon icon="mdi:dots-horizontal"></ha-icon></button>
        </div>
        <div class="lbl">TV control (CEC)</div><div class="row gap">${tv}</div>
        <div class="lbl">Source control (CEC to ${esc(sp.attributes.source || "current input")})</div><div class="row gap">${src}</div>
        ${serial ? `<div class="lbl">Custom commands</div><div class="row gap">${serial}</div>` : ""}
        <div class="line"><span>Output stream</span>${sb.stream ? `<button class="b pill ${sb.stream.state === "on" ? "on" : ""}" data-act="toggle" data-eid="${esc(sb.stream.entity_id)}"><span>${sb.stream.state === "on" ? "On" : "Off"}</span></button>` : ""}</div>
        <div class="line"><span>Scaler</span>${scaler}</div>
        <div class="line"><span>Screen connected</span><span class="${sb.link && sb.link.state === "on" ? "okt" : "badt"}">${sb.link ? (sb.link.state === "on" ? "Connected" : sb.link.state === "off" ? "Not connected" : "Unknown") : "Unknown"}</span></div>
      </div>`;

    this.shadowRoot.innerHTML = `${STYLE}<ha-card>${head}<div class="grid">${cards}</div>${detail}</ha-card>`;
  }
}

const STYLE = `<style>
  ha-card { padding: 12px; background: none; box-shadow: none; border: none; }
  .box { background: var(--ha-card-background, var(--card-background-color)); border: 1px solid var(--divider-color);
         border-radius: var(--ha-card-border-radius, 12px); padding: 12px 14px; margin-bottom: 10px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 10px; margin-bottom: 0; }
  .grid .box { margin-bottom: 0; }
  .grid + .box { margin-top: 10px; }
  .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .gap { margin-top: 6px; }
  .grow { flex: 1; min-width: 0; }
  .t { font-weight: 500; font-size: 15px; color: var(--primary-text-color); }
  .s { font-size: 12px; color: var(--secondary-text-color); }
  .s.bad, .badt { color: var(--error-color); }
  .okt { color: var(--success-color, #4caf50); }
  ha-icon { --mdc-icon-size: 18px; }
  ha-icon.big { --mdc-icon-size: 22px; color: var(--secondary-text-color); }
  .lbl { font-size: 12px; color: var(--secondary-text-color); margin: 12px 0 2px; }
  .row .lbl { margin: 0 2px 0 0; }
  .push { margin-left: auto !important; }
  .b { display: inline-flex; align-items: center; justify-content: center; gap: 4px; height: 32px; padding: 0 10px;
       border-radius: 8px; border: 1px solid var(--divider-color); background: transparent; color: var(--primary-text-color);
       font: inherit; font-size: 13px; cursor: pointer; }
  .b:hover { background: var(--secondary-background-color); }
  .b:disabled { opacity: .45; cursor: default; }
  .b.on { background: rgba(var(--rgb-primary-color, 3, 169, 244), .15); color: var(--primary-color); border-color: var(--primary-color); }
  .out { cursor: pointer; }
  .out.sel { border: 2px solid var(--primary-color); padding: 11px 13px; }
  .ins { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; margin-top: 10px; }
  .ins .b { padding: 0 4px; font-size: 12px; }
  .ins .b span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ins .b.nc { color: var(--disabled-text-color, var(--secondary-text-color)); }
  .dot { width: 8px; height: 8px; border-radius: 50%; }
  .dot.ok { background: var(--success-color, #4caf50); }
  .dot.no { background: var(--error-color); }
  .line { display: flex; justify-content: space-between; align-items: center; font-size: 13px; padding: 7px 0;
          border-top: 1px solid var(--divider-color); color: var(--primary-text-color); }
  .line:first-of-type { margin-top: 12px; }
  select { height: 32px; border-radius: 8px; border: 1px solid var(--divider-color); padding: 0 8px; font: inherit; font-size: 13px;
           background: var(--card-background-color); color: var(--primary-text-color); }
  .empty { padding: 16px; color: var(--secondary-text-color); }
</style>`;

if (!customElements.get("phd-matrix-card")) {
  customElements.define("phd-matrix-card", PhdMatrixCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "phd-matrix-card",
    name: "PHD Matrix",
    description: "Route inputs, control TVs and sources over CEC, presets and custom commands for a PHD Solutions matrix.",
  });
}
