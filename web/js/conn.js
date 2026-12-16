// conn.js - the Yahoo status button in the top bar: does Yahoo answer with your keys yet?
// The server learns from every real Yahoo request and reuses an answer for 10 minutes, so checking costs
// at most one small request: when the app opens, when you click "Check now", or when you come back to
// this tab after 15 minutes. It uses your real keys even in demo mode.

const CONN_TEXT = {
  checking:   {tone: "idle", icon: "clock", short: "Checking Yahoo", title: "Checking Yahoo",
               text: "Asking Yahoo whether your keys work."},
  connected:  {tone: "ok", icon: "check", short: "Yahoo connected", title: "Connected to Yahoo",
               text: "Yahoo is answering with your keys."},
  waiting:    {tone: "warn", icon: "clock", short: "Waiting for Yahoo", title: "Waiting for Yahoo access",
               text: "You're signed in, but Yahoo hasn't turned on Fantasy Sports access for your app yet. There's nothing to fix on your end. This turns green as soon as they do."},
  signed_out: {tone: "idle", icon: "plug", short: "Yahoo not connected", title: "Not connected to Yahoo",
               text: "Sign in with your Yahoo app's Client ID and Client Secret to connect your league."},
  expired:    {tone: "warn", icon: "alert", short: "Sign in again", title: "Sign in to Yahoo again",
               text: "Yahoo didn't accept the saved sign-in. Re-connect Yahoo with your app's Client ID and Client Secret."},
  busy:       {tone: "warn", icon: "clock", short: "Yahoo is busy", title: "Yahoo asked the app to slow down",
               text: "Yahoo is limiting requests right now. Try again in a few minutes."},
  down:       {tone: "bad", icon: "alert", short: "Yahoo is down", title: "Yahoo is having problems",
               text: "Yahoo's servers answered with an error. Try again later."},
  offline:    {tone: "bad", icon: "alert", short: "Can't reach Yahoo", title: "Can't reach Yahoo",
               text: "The app couldn't reach Yahoo. Check your internet connection."},
  error:      {tone: "bad", icon: "alert", short: "Yahoo error", title: "Something went wrong talking to Yahoo",
               text: "Yahoo's answer wasn't what the app expected."},
};
let CONN_STATE = {state: "checking"};
let CONN_SEEN = 0;        // when this page last got an answer
let CONN_BUSY = false;    // a check is running

const connText = () => CONN_TEXT[CONN_STATE.state] || CONN_TEXT.error;

function connWhen(sec) {
  if (!sec) return "";
  const d = new Date(sec * 1000), today = new Date().toDateString() === d.toDateString();
  const t = d.toLocaleTimeString([], {hour: "numeric", minute: "2-digit"});
  return today ? `Today at ${t}` : `${d.toLocaleDateString([], {month: "short", day: "numeric"})} at ${t}`;
}

// "Yahoo said: “…” (error 403)" in plain words; empty when Yahoo said nothing useful
function connSaid(s) {
  if (!s.yahoo_message) return "";
  const code = s.http_status ? ` (error ${s.http_status})` : "";
  return s.state === "offline" ? `The error was: ${s.yahoo_message}` : `Yahoo said: “${s.yahoo_message}”${code}`;
}

function renderConn() {
  const s = CONN_STATE, t = connText(), btn = $("connBtn");
  btn.dataset.tone = CONN_BUSY ? "idle" : t.tone;
  btn.classList.toggle("checking", CONN_BUSY || s.state === "checking");
  btn.innerHTML = `${icon(CONN_BUSY ? "clock" : t.icon)}<span class="lbl tb-hide-m">${esc2(CONN_BUSY ? "Checking Yahoo" : t.short)}</span>`;
  btn.setAttribute("aria-label", `Yahoo status: ${t.title}. Show details`);
  btn.title = `${t.title}. Click for details.`;
  // The banner is for when the app needs Yahoo for real data (demo off) and Yahoo isn't answering.
  const ban = $("connBanner"), show = typeof STATUS !== "undefined" && STATUS && !STATUS.demo && !["connected", "checking"].includes(s.state);
  ban.classList.toggle("hidden", !show);
  if (show) {
    ban.dataset.tone = t.tone;
    const said = connSaid(s);
    ban.innerHTML = `${icon(t.icon)}<div><b>${esc2(t.title)}.</b> ${said ? `<span class="q">${esc2(said)}</span>` : esc2(t.text)}</div>
      <button class="btn ghost sm" type="button" id="connMore">Details</button>`;
    $("connMore").onclick = openConn;
  }
  if ($("connDlg").open) renderConnDlg();
}

function renderConnDlg() {
  const s = CONN_STATE, t = connText();
  $("connTitle").innerHTML = `<span class="conn-ic" data-tone="${t.tone}">${icon(t.icon)}</span>${esc2(t.title)}`;
  $("connText").textContent = t.text + (s.state === "connected" && STATUS.demo ? " Turn off demo mode to load your real league." : "");
  const said = connSaid(s);
  $("connYahoo").textContent = said;
  $("connYahoo").classList.toggle("hidden", !said);
  const meta = [];
  if (s.state === "connected" && s.leagues != null) meta.push(["Leagues Yahoo shows you", String(s.leagues)]);
  if (s.app_key) meta.push(["Yahoo app key", `ends in ${s.app_key.replace("…", "")}`]);
  if (s.checked_at) meta.push(["Last checked", connWhen(s.checked_at)]);
  $("connMeta").innerHTML = meta.map(([k, v]) => `<dt>${esc2(k)}</dt><dd>${esc2(v)}</dd>`).join("");
  const act = $("connAction");
  if (["signed_out", "expired"].includes(s.state)) { act.classList.remove("hidden"); act.textContent = s.state === "expired" ? "Re-connect Yahoo" : "Sign in to Yahoo"; act.onclick = () => { $("connDlg").close(); $("authDlg").showModal(); }; }
  else if (s.state === "connected" && STATUS.demo) { act.classList.remove("hidden"); act.textContent = "Turn off demo mode"; act.onclick = async () => { await call("/api/demo", {on: false}); location.reload(); }; }
  else act.classList.add("hidden");
  $("connCheck").disabled = CONN_BUSY || s.state === "signed_out";
  $("connCheck").textContent = CONN_BUSY ? "Checking…" : "Check now";
}

function openConn() { renderConnDlg(); $("connDlg").showModal(); }

async function checkConnection(refresh = false) {
  if (CONN_BUSY) return;
  CONN_BUSY = true; renderConn();
  const before = store.get("conn.last", null);
  try {
    CONN_STATE = await call("/api/connection", {refresh});
    CONN_SEEN = Date.now();
    if (CONN_STATE.state === "connected" && before && before !== "connected")
      toast(STATUS.demo ? "Yahoo access is on. Turn off demo mode to load your league." : "Yahoo access is on.", 8000);
    store.set("conn.last", CONN_STATE.state);
  } catch (e) {
    CONN_STATE = {state: "error", yahoo_message: e.message || String(e)};
  } finally {
    CONN_BUSY = false; renderConn();
  }
}

$("connBtn").onclick = openConn;
$("connCheck").onclick = () => checkConnection(true);
$("connClose").onclick = () => $("connDlg").close();
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && CONN_SEEN && Date.now() - CONN_SEEN > 15 * 60 * 1000) checkConnection(false);
});
