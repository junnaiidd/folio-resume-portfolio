const f = document.getElementById("f"), pv = document.getElementById("pv"), wrap = document.getElementById("frame-wrap");
const a4 = pv.dataset.fit === "a4";
let timer, seq = 0, localPhoto = null;
function formData() { const d = new FormData(f); d.delete("photo"); if (localPhoto) d.append("new_photo", "1"); return d; }
async function refresh() {
  const n = ++seq;
  try {
    const res = await fetch(pv.dataset.url, { method: "POST", body: formData() });
    if (!res.ok) throw new Error(res.status);
    if (n === seq) pv.srcdoc = await res.text();
  } catch (e) { pv.srcdoc = "<p style='font:14px sans-serif;color:#b42318;padding:16px'>Preview couldn't update. Check your connection and keep editing.</p>"; }
}
const queue = () => { clearTimeout(timer); timer = setTimeout(refresh, 250); };
function fit() {
  const s = Math.min(1, wrap.clientWidth / 794);
  pv.style.transform = `scale(${s})`; wrap.style.height = (pv.offsetHeight * s) + "px";
}
pv.addEventListener("load", () => {
  if (localPhoto) { const im = pv.contentDocument.querySelector("img.rphoto"); if (im) im.src = localPhoto; }
  if (!a4) return; pv.style.height = pv.contentDocument.documentElement.scrollHeight + "px"; fit(); });
if (a4) addEventListener("resize", fit);
f.addEventListener("input", queue);
f.addEventListener("change", queue);
const photoIn = f.querySelector('input[type=file][data-preview="resume"]');
if (photoIn) photoIn.addEventListener("change", () => {
  const file = photoIn.files[0], hint = photoIn.parentElement.querySelector("small"); localPhoto = null; hint.classList.remove("err");
  if (!file) return queue();
  if (!/^image\/(png|jpeg|webp)$/.test(file.type) || file.size > 2 * 1024 * 1024) {
    hint.textContent = "Choose a PNG, JPG or WebP image up to 2 MB."; hint.classList.add("err"); photoIn.value = ""; return queue();
  }
  const rd = new FileReader(); rd.onload = () => { localPhoto = rd.result; queue(); }; rd.readAsDataURL(file);
});
f.querySelectorAll("fieldset[data-group]").forEach(fs => {
  fs.querySelector(".add").onclick = () => { fs.querySelector(".rows").append(fs.querySelector("template").content.cloneNode(true)); queue(); };
});
f.addEventListener("click", e => { if (e.target.classList.contains("rm")) { e.target.closest(".item").remove(); queue(); } });
refresh();
