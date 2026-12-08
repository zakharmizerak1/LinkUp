// Застосовує збережену тему до першого малювання, щоб не було «спалаху» світлої теми.
// Окремий файл, бо CSP забороняє inline-скрипти (script-src 'self').
(function () {
  try {
    var theme = localStorage.getItem('linkup_theme');
    if (theme === 'light' || theme === 'dark') document.documentElement.setAttribute('data-theme', theme);
  } catch (e) { /* сховище недоступне — лишається системна тема */ }
})();
