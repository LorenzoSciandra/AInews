/* La lavagna si apre in scuro. Una scelta esplicita sul dispositivo ha la precedenza. */
(function () {
  var theme = "dark";
  try {
    var saved = localStorage.getItem("ainews:theme");
    if (saved === "light" || saved === '"light"') theme = "light";
  } catch (e) { /* La pagina funziona anche senza memoria locale. */ }
  document.documentElement.setAttribute("data-theme", theme);
})();
