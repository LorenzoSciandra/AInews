(function () {
  document.querySelectorAll(".proof-map").forEach(function (fig) {
    const steps = fig.querySelector("[data-steps]");
    const notes = fig.querySelectorAll(".proof-notes p");
    const buttons = steps.querySelectorAll("button");
    function select(i) {
      buttons.forEach((b, n) => b.setAttribute("aria-pressed", String(n === i)));
      notes.forEach((p, n) => { p.hidden = n !== i; });
      fig.dataset.stage = String(i);
    }
    buttons.forEach((btn, i) => btn.addEventListener("click", () => select(i)));
    select(0);
    steps.hidden = false;
  });
  const reader = document.querySelector("[data-reader]");
  if (reader) {
    const btn = reader.querySelector("button");
    btn.hidden = false;
    btn.addEventListener("click", () => {
      const active = document.body.classList.toggle("reading-focus");
      btn.setAttribute("aria-pressed", String(active));
      btn.querySelectorAll("span").forEach(s => { s.hidden = !s.hidden; });
    });
  }
  const share = document.querySelector("[data-share]");
  if (share && (navigator.share || navigator.clipboard)) {
    share.hidden = false;
    share.addEventListener("click", async () => {
      const url = new URL(location.pathname, location.origin).href;
      try {
        if (navigator.share) await navigator.share({title: document.title, url});
        else {
          await navigator.clipboard.writeText(url);
          share.querySelector("span").textContent = share.dataset.copied;
        }
      } catch (e) {
        if (e.name !== "AbortError") window.prompt(share.dataset.copy, url);
      }
    });
  }
})();
