/* AI News · miglioramenti progressivi. Senza JavaScript il sito resta leggibile e navigabile. */
(function () {
  "use strict";
  const messages = JSON.parse(document.getElementById("client-i18n")?.textContent || "{}");
  const tr = key => messages[key] || key;
  const language = document.documentElement.lang || "it";

  // --- Memoria locale prudente: se è disattivata, tutto continua a funzionare --------------
  var store = (function () {
    var ok = false;
    try { localStorage.setItem("ainews:test", "1"); localStorage.removeItem("ainews:test"); ok = true; } catch (e) { ok = false; }
    function get(k, d) { if (!ok) return d; try { var v = localStorage.getItem("ainews:" + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } }
    function set(k, v) { if (!ok) return false; try { localStorage.setItem("ainews:" + k, JSON.stringify(v)); return true; } catch (e) { return false; } }
    function clearAll() {
      if (!ok) return;
      var keys = [];
      for (var i = 0; i < localStorage.length; i++) { var k = localStorage.key(i); if (k && k.indexOf("ainews:") === 0) keys.push(k); }
      keys.forEach(function (k) { localStorage.removeItem(k); });
      try { sessionStorage.clear(); } catch (e) { /* niente */ }
    }
    return { ok: ok, get: get, set: set, clearAll: clearAll };
  })();
  var session = {
    get: function (k) { try { return sessionStorage.getItem("ainews:" + k); } catch (e) { return null; } },
    set: function (k, v) { try { sessionStorage.setItem("ainews:" + k, v); } catch (e) { /* niente */ } }
  };
  document.documentElement.classList.add("js");
  if (!store.ok) document.documentElement.classList.add("no-storage");

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function fmtTime(d) {
    return d.toLocaleString(language, { timeZone: "Europe/Rome", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  }

  // --- Visita: l'inizio è fissato una volta per sessione ----------------------------------
  // Così un aggiornamento pubblicato durante la lettura non sparisce dal riepilogo.
  var visitStart = session.get("visitStart");
  if (!visitStart) {
    visitStart = new Date().toISOString();
    session.set("visitStart", visitStart);
    var previous = store.get("lastVisit", null);
    session.set("prevVisit", previous || "");
    store.set("lastVisit", visitStart);
  }
  var prevVisit = session.get("prevVisit") || "";

  // --- Tema ---------------------------------------------------------------------------
  var themeBtn = $("[data-theme-toggle]");
  if (themeBtn) {
    themeBtn.hidden = false;
    var syncTheme = function () {
      var t = document.documentElement.getAttribute("data-theme") ||
        (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      var tl = $("[data-theme-label]", themeBtn) || themeBtn;
      tl.textContent = t === "dark" ? tr("Tema chiaro") : tr("Tema scuro");
      themeBtn.setAttribute("aria-label", t === "dark" ? tr("Passa al tema chiaro") : tr("Passa al tema scuro"));
    };
    themeBtn.addEventListener("click", function () {
      var cur = document.documentElement.getAttribute("data-theme") ||
        (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      var next = cur === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      try { localStorage.setItem("ainews:theme", next); } catch (e) { /* niente */ }
      syncTheme();
    });
    syncTheme();
  }

  // --- Profondità: URL esplicito > preferenza salvata > «In breve» ------------------------
  var urlLevel = new URLSearchParams(location.search).get("livello");
  var savedLevel = store.get("level", "");
  var effectiveLevel = urlLevel || savedLevel || "";
  if (effectiveLevel && !urlLevel) {
    // Propaga la preferenza ai link verso le storie (senza cambiare l'URL della pagina corrente).
    $$("a[data-story-link]").forEach(function (a) {
      var u = new URL(a.href, location.href);
      if (!u.searchParams.get("livello")) { u.searchParams.set("livello", effectiveLevel); a.href = u.pathname + u.search; }
    });
  }

  var depth = $("[data-depth]");
  if (depth) {
    var panels = $$("[data-level-panel]");
    var buttons = $$("[data-level]", depth);
    var show = function (level, push) {
      panels.forEach(function (p) { p.hidden = p.getAttribute("data-level-panel") !== level; });
      buttons.forEach(function (b) {
        var on = b.getAttribute("data-level") === level;
        b.setAttribute("aria-current", on ? "true" : "false");
      });
      if (push) {
        var u = new URL(location.href);
        u.searchParams.set("livello", level);
        history.replaceState(history.state, "", u.pathname + u.search + u.hash);
        $$("a[data-keep-level], a[data-story-link]").forEach(function (a) {
          var lu = new URL(a.href, location.href); lu.searchParams.set("livello", level); a.href = lu.pathname + lu.search;
        });
      }
    };
    if (!urlLevel && savedLevel) show(savedLevel, false);
    buttons.forEach(function (b) {
      b.addEventListener("click", function (ev) {
        ev.preventDefault();
        var level = b.getAttribute("data-level");
        var y = window.scrollY;
        show(level, true);
        store.set("level", level);
        window.scrollTo(0, y); // il cambio di livello non fa perdere il punto di lettura
        var target = $("[data-level-panel='" + level + "'] h2, [data-level-panel='" + level + "'] h3");
        if (target) { target.setAttribute("tabindex", "-1"); target.focus({ preventScroll: true }); }
      });
    });
  }

  // --- Storie lette e salvate --------------------------------------------------------------
  var storyEl = $("[data-story-uid]");
  if (storyEl) {
    var read = store.get("read", {});
    read[storyEl.getAttribute("data-story-uid")] = parseInt(storyEl.getAttribute("data-revision"), 10) || 1;
    store.set("read", read);
  }
  function savedList() { return store.get("saved", []); }
  $$("[data-save]").forEach(function (btn) {
    if (!store.ok) { btn.hidden = true; return; }
    btn.hidden = false;
    var uid = btn.getAttribute("data-save");
    var sync = function () {
      var on = savedList().indexOf(uid) !== -1;
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      ($("[data-save-label]", btn) || btn).textContent = on ? tr("Salvata") : tr("Salva");
    };
    btn.addEventListener("click", function () {
      var list = savedList(); var i = list.indexOf(uid);
      if (i === -1) list.unshift(uid); else list.splice(i, 1);
      const schedule = store.get("reviewDue", {});
      Object.keys(schedule).forEach(id => { if (!list.slice(0,200).includes(id)) delete schedule[id]; });
      store.set("reviewDue", schedule);
      store.set("saved", list.slice(0, 200));
      sync();
    });
    sync();
  });

  function readParam() {
    var read = store.get("read", {}); var parts = [];
    Object.keys(read).slice(0, 200).forEach(function (k) { parts.push(k + ":" + read[k]); });
    return parts.join(",");
  }

  // --- Oggi: «Dall'ultima visita», «Seguo» e «Scopri» -----------------------------------
  var since = $("[data-since-last-visit]");
  if (since && prevVisit) {
    var url = (language === "it" ? "" : "/" + language) + "/frammenti/novita/?dal=" + encodeURIComponent(prevVisit) + "&letti=" + encodeURIComponent(readParam());
    fetch(url, { credentials: "same-origin" }).then(function (r) { return r.ok ? r.text() : ""; }).then(function (html) {
      if (!html) return;
      var body = $("[data-since-body]", since);
      body.innerHTML = html;
      var label = $("[data-since-label]", since);
      if (label) label.textContent = tr("dalla tua ultima visita, ") + fmtTime(new Date(prevVisit));
      since.hidden = false;
      var first = $("[data-first-visit]");
      if (first) first.hidden = true;
    }).catch(function () { /* resta il riepilogo delle ultime 24 ore */ });
  }

  var interests = store.get("interests", []);
  var entityInterests = store.get("entities", []);
  var scopriOn = store.get("scopri", true);
  var topicNames = {};
  $$("[data-topic-name]").forEach(function (el) { topicNames[el.getAttribute("data-topic-name")] = el.textContent; });
  function matches(card) {
    var t = (card.getAttribute("data-topics") || "").split(" ").filter(Boolean);
    var e = (card.getAttribute("data-entities") || "").split(" ").filter(Boolean);
    var hit = t.filter(function (x) { return interests.indexOf(x) !== -1; });
    var hitE = e.filter(function (x) { return entityInterests.indexOf(x) !== -1; });
    return hit.concat(hitE);
  }
  $$("[data-story-card]").forEach(function (card) {
    var hit = matches(card);
    if (hit.length) {
      card.classList.add("is-followed");
      var meta = $(".meta", card);
      if (meta) {
        var b = document.createElement("span"); b.className = "badge followed";
        b.textContent = tr("Segui: ") + (topicNames[hit[0]] || hit[0]);
        meta.appendChild(b);
      }
      var why = $("[data-why-list]", card);
      if (why) {
        var dt = document.createElement("dt"); dt.textContent = tr("Tema seguito");
        var dd = document.createElement("dd"); dd.textContent = hit.map(function (h) { return topicNames[h] || h; }).join(", ");
        why.insertBefore(dd, why.firstChild); why.insertBefore(dt, why.firstChild);
      }
    }
  });
  var follow = $("[data-follow]");
  if (follow && store.ok) {
    var list = $("[data-follow-list]", follow);
    var cards = $$("[data-story-card]").filter(function (c) { return c.classList.contains("is-followed") && !c.closest("[data-follow]"); });
    if (interests.length || entityInterests.length) {
      follow.hidden = false;
      $("[data-follow-empty]", follow).hidden = cards.length > 0;
      cards.slice(0, 6).forEach(function (c) {
        var li = document.createElement("li"); li.className = "card";
        var a = $("h2 a, h3 a", c);
        if (!a) return;
        var link = document.createElement("a"); link.href = a.getAttribute("href"); link.textContent = a.textContent;
        var h = document.createElement("h3"); h.appendChild(link); li.appendChild(h);
        list.appendChild(li);
      });
    } else {
      follow.hidden = false;
      $("[data-follow-empty]", follow).hidden = true;
      $("[data-follow-setup]", follow).hidden = false;
    }
  }
  var discover = $("[data-discover]");
  if (discover) {
    if (!scopriOn || !(interests.length || entityInterests.length)) {
      discover.hidden = true;
    } else {
      var candidate = $$("[data-story-card][data-band='evidenza']").filter(function (c) { return !c.classList.contains("is-followed"); })[0];
      if (candidate) {
        var a2 = $("h2 a, h3 a", candidate);
        var slot = $("[data-discover-slot]", discover);
        var link2 = document.createElement("a"); link2.href = a2.getAttribute("href"); link2.textContent = a2.textContent;
        slot.appendChild(link2);
        discover.hidden = false;
      }
    }
  }

  // --- Salvati -----------------------------------------------------------------------------
  var savedBox = $("[data-saved-list]");
  if (savedBox) {
    if (!store.ok) {
      $("[data-saved-nostorage]").hidden = false;
    } else {
      const due = store.get("reviewDue", {});
      var ids = savedList().slice().sort((a,b) => Number(due[b]?.at <= Date.now()) - Number(due[a]?.at <= Date.now()));
      if (!ids.length) { $("[data-saved-empty]").hidden = false; }
      else {
        fetch((language === "it" ? "" : "/" + language) + "/frammenti/storie/?ids=" + encodeURIComponent(ids.join(",")), { credentials: "same-origin" })
          .then(r => r.ok ? r.text() : "").then(html => {
            savedBox.innerHTML = html;
            savedBox.hidden = false;
            $$("[data-review]", savedBox).forEach(box => {
              const id = box.dataset.review;
              const badge = $("[data-review-due]", box);
              const btn = $("[data-repeat]", box);
              const note = $("[data-review-set]", box);
              badge.hidden = !due[id] || (due[id].at > Date.now() && due[id].version === box.dataset.version);
              btn.hidden = false;
              btn.addEventListener("click", () => {
                const schedule = store.get("reviewDue", {});
                schedule[id] = {at: Date.now() + 86400000, version: box.dataset.version};
                if (store.set("reviewDue", schedule)) {
                  note.hidden = false;
                  badge.hidden = btn.hidden = true;
                }
              });
            });
          });
      }
    }
  }

  // --- Preferenze ----------------------------------------------------------------------------
  var prefs = $("[data-preferences]");
  if (prefs) {
    if (!store.ok) { $("[data-prefs-nostorage]").hidden = false; }
    $$("input[name='interest']", prefs).forEach(function (i) { i.checked = interests.indexOf(i.value) !== -1; });
    $$("input[name='entity']", prefs).forEach(function (i) { i.checked = entityInterests.indexOf(i.value) !== -1; });
    $$("input[name='level']", prefs).forEach(function (i) { i.checked = i.value === (savedLevel || "breve"); });
    var sc = $("input[name='scopri']", prefs); if (sc) sc.checked = !!scopriOn;
    prefs.addEventListener("submit", function (ev) {
      ev.preventDefault();
      store.set("interests", $$("input[name='interest']:checked", prefs).map(function (i) { return i.value; }));
      store.set("entities", $$("input[name='entity']:checked", prefs).map(function (i) { return i.value; }));
      var lv = $("input[name='level']:checked", prefs); store.set("level", lv ? lv.value : "breve");
      store.set("scopri", !!(sc && sc.checked));
      var st = $("[data-prefs-status]"); st.textContent = tr("Preferenze salvate su questo dispositivo."); st.focus();
    });
    var clear = $("[data-clear-local]");
    if (clear) clear.addEventListener("click", function () {
      if (!confirm(tr("Cancellare interessi, salvati, cronologia di lettura e ultima visita da questo dispositivo?"))) return;
      store.clearAll();
      var st = $("[data-prefs-status]"); st.textContent = tr("Dati locali cancellati."); st.focus();
      $$("input[type='checkbox']", prefs).forEach(function (i) { i.checked = false; });
    });
  }

  // --- Esplora: filtri automatici e ritorno alla posizione ------------------------------
  var filterForm = $("[data-filters]");
  if (filterForm) {
    $$("input[type='checkbox'], select", filterForm).forEach(function (el) {
      el.addEventListener("change", function () { filterForm.requestSubmit ? filterForm.requestSubmit() : filterForm.submit(); });
    });
  }
  if (document.body.hasAttribute("data-restore-scroll")) {
    var key = "scroll:" + location.pathname + location.search;
    var y = session.get(key);
    if (y) window.scrollTo(0, parseInt(y, 10));
    session.set("lastSearch", location.pathname + location.search);
    window.addEventListener("pagehide", function () { session.set(key, String(window.scrollY)); });
  }
  var backLink = $("[data-back-to-search]");
  if (backLink && !backLink.getAttribute("href")) {
    var last = session.get("lastSearch");
    if (last) { backLink.setAttribute("href", last); backLink.hidden = false; }
  }

  // --- Figure a passi (grafica AlphaProof, spiegazioni visive): animate solo a comando -----
  $$("[data-stepper]").forEach(function (fig) {
    var steps = $$("[data-step]", fig);
    var parts = $$("[data-step-part]", fig);
    var list = $(".pipeline", fig) || fig;
    var live = $("[data-step-live]", fig);
    var count = $("[data-step-count]", fig);
    var play = $("[data-play]", fig);
    var playLabel = play.textContent;
    var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Le spiegazioni visive partono complete: chi non tocca nulla vede subito tutta la figura.
    var startAtEnd = fig.getAttribute("data-start") === "end";
    var controls = $("[data-step-controls]", fig);
    controls.hidden = false;
    var last = steps.length - 1;
    var idx = -1; var timer = null; var touched = false;
    var render = function () {
      steps.forEach(function (s, i) { s.classList.toggle("on", i <= idx); s.setAttribute("aria-current", i === idx ? "step" : "false"); });
      parts.forEach(function (p) { p.classList.toggle("on", Number(p.getAttribute("data-step-part")) <= idx); });
      if (count) count.textContent = idx >= 0 ? (idx + 1) + " / " + steps.length : "";
      if (!live || (startAtEnd && !touched)) return;
      var what = idx >= 0 ? (startAtEnd ? steps[idx].textContent.trim() : steps[idx].getAttribute("data-step")) : "";
      live.textContent = idx >= 0 ? tr("Passo ") + (idx + 1) + tr(" di ") + steps.length + ": " + what : "";
    };
    var stop = function () { if (timer) { clearInterval(timer); timer = null; } play.textContent = playLabel; };
    list.classList.remove("static");
    idx = (reduce || startAtEnd) ? last : -1;
    render();
    touched = true;
    play.addEventListener("click", function () {
      if (timer) { stop(); return; }
      if (reduce) { idx = last; render(); return; }
      if (idx >= last) idx = -1;
      this.textContent = tr("Ferma");
      timer = setInterval(function () { idx++; render(); if (idx >= last) stop(); }, startAtEnd ? 2600 : 1400);
      idx++; render();
    });
    $("[data-next]", fig).addEventListener("click", function () { stop(); idx = Math.min(idx + 1, last); render(); });
    $("[data-prev]", fig).addEventListener("click", function () { stop(); idx = Math.max(idx - 1, 0); render(); });
    $("[data-reset]", fig).addEventListener("click", function () { stop(); idx = reduce ? last : (startAtEnd ? 0 : -1); render(); });
  });
})();
