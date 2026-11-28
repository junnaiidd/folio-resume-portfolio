document.querySelectorAll("[data-copy]").forEach(b => b.addEventListener("click", async () => {
  const done = () => { b.textContent = "Copied"; setTimeout(() => b.textContent = "Copy link", 1800); };
  try { await navigator.clipboard.writeText(b.dataset.copy); done(); }
  catch (e) { const t = document.createElement("textarea"); t.value = b.dataset.copy; document.body.append(t); t.select(); document.execCommand("copy"); t.remove(); done(); }
}));
