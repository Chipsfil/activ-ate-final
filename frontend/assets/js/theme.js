/* Applies the stored light/dark choice before the first paint (no flash).
   Without a stored choice the page follows the operating system (CSS media query).
   The toggle itself lives in motion.js. */
(function () {
  var t = null;
  try { t = localStorage.getItem('activate.theme'); } catch (e) { /* storage blocked */ }
  if (t === 'dark' || t === 'light') document.documentElement.setAttribute('data-theme', t);
})();
