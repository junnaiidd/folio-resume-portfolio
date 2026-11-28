const f = document.getElementById("f"), pv = document.getElementById("pv"), wrap = document.getElementById("frame-wrap"), rep = document.getElementById("report");
const a4 = pv.dataset.fit === "a4";
let timer, seq = 0;
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function formData() { const d = new FormData(f); d.delete("photo"); return d; }
function showReport(h) {
  if (!rep || !h) return;
  let r; try { r = JSON.parse(h); } catch (e) { return; }
  const li = a => a.map(x => `<li>${esc(x)}</li>`).join("");
  const cats = r.categories.map(c => `<li><b>${esc(c.name)}</b> ${c.skipped ? "(not evaluated)" : c.got + "/" + c.max}${c.notes.length ? `<ul>${li(c.notes)}</ul>` : ""}</li>`).join("");
  rep.hidden = false;
  rep.innerHTML = `<div class="rhead"><span class="chip ${r.ready ? "ok" : "bad"}">${r.ready ? "Ready to export" : "Needs attention"}</span><strong>${r.score}/100</strong><span class="muted">${r.pages === 1 ? "Fits one page" : r.pages + " pages"}</span></div>`
    + (r.critical.length ? `<ul class="crit">${li(r.critical)}</ul>` : "")
    + `<p class="rec">Suggested layout: <b>${esc(r.recommended.label)}</b>, ${esc(r.recommended.why)}.</p>`
    + `<details><summary>Score breakdown and suggestions</summary><ul class="cats">${cats}</ul>${r.hints.length ? `<p><b>Suggestions to review</b></p><ul>${li(r.hints)}</ul>` : ""}<p class="muted">Scores come from checks on your actual content. They do not guarantee ATS results or interviews.</p></details>`;
}
async function refresh() {
  const n = ++seq;
  try {
    const res = await fetch(pv.dataset.url, { method: "POST", body: formData() });
    if (!res.ok) throw new Error(res.status);
    const html = await res.text();
    if (n === seq) { pv.srcdoc = html; showReport(res.headers.get("X-Resume-Report")); }
  } catch (e) { pv.srcdoc = "<p style='font:14px sans-serif;color:#b42318;padding:16px'>Preview couldn't update. Check your connection and keep editing.</p>"; }
}
const queue = () => { clearTimeout(timer); timer = setTimeout(refresh, 250); };
function fit() {
  const s = Math.min(1, wrap.clientWidth / 794);
  pv.style.transform = `scale(${s})`; wrap.style.height = (pv.offsetHeight * s) + "px";
}
pv.addEventListener("load", () => { if (!a4) return; pv.style.height = pv.contentDocument.documentElement.scrollHeight + "px"; fit(); });
if (a4) addEventListener("resize", fit);
f.addEventListener("input", queue);
f.addEventListener("change", queue);
f.querySelectorAll("fieldset[data-group]").forEach(fs => {
  fs.querySelector(".add").onclick = () => { fs.querySelector(".rows").append(fs.querySelector("template").content.cloneNode(true)); queue(); };
});
f.addEventListener("click", e => { if (e.target.classList.contains("rm")) { e.target.closest(".item").remove(); queue(); } });
refresh();
