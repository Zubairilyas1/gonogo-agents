// Applies the saved light/dark theme before the app renders, so there is no flash of the
// wrong theme. A separate file because the Content-Security-Policy (docker/nginx.conf)
// allows only same-origin scripts, never inline ones.
(function () {
  try {
    var saved = localStorage.getItem("gonogo.theme");
    var theme = saved === "light" || saved === "dark" ? saved : "dark";
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
  } catch (e) {
    // storage unavailable: keep the dark default from <html data-theme="dark">
  }
})();
