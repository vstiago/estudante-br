(function () {
  "use strict";
  var root = document.documentElement;
  try {
    var theme = window.localStorage.getItem("ecobr:theme");
    if (theme === null) {
      var legacyTheme = window.localStorage.getItem("estudante_br_theme_v1");
      if (legacyTheme) {
        theme = legacyTheme.replace(/^"+|"+$/g, "");
      }
    }
    if (theme === "light" || theme === "dark") {
      root.setAttribute("data-theme", theme);
    }

    var font = window.localStorage.getItem("ecobr:font");
    if (font === null) {
      var legacyFont = window.localStorage.getItem("estudante_br_font_scale_v1");
      if (legacyFont) {
        font = legacyFont.replace(/^"+|"+$/g, "");
      }
    }
    if (font === "sm" || font === "md" || font === "lg" || font === "xl") {
      root.dataset.fontScale = font;
    }
  } catch (_err) {
    // Storage indisponivel
  }
})();
