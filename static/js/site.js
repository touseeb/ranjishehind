// Share buttons: the phone's own share sheet where it exists, otherwise copy the link.
document.addEventListener('click', async function (e) {
  var btn = e.target.closest('[data-share]');
  if (!btn) return;
  var url = new URL(btn.dataset.share, location.origin).href;
  if (navigator.share) {
    try { await navigator.share({ title: btn.dataset.title, url: url }); return; }
    catch (err) { if (err.name === 'AbortError') return; }
  }
  var label = btn.querySelector('span');
  try {
    await navigator.clipboard.writeText(url);
    label.textContent = 'لنک کاپی ہو گیا';
    btn.classList.add('is-done');
    setTimeout(function () { label.textContent = 'شیئر کریں'; btn.classList.remove('is-done'); }, 2000);
  } catch (err) { window.prompt('Copy this link', url); }
});
