// Share buttons open one menu: a link per app, copy, and the device's own share sheet where it has one.
(function () {
  var menu = document.getElementById('share-menu');
  var copyLabel = menu.querySelector('[data-copy] span');
  var more = menu.querySelector('[data-more]');
  var story;
  more.hidden = !navigator.share;

  function open(btn) {
    story = { title: btn.dataset.title, url: new URL(btn.dataset.share, location.origin).href };
    var t = encodeURIComponent(story.title), u = encodeURIComponent(story.url);
    var links = {
      whatsapp: 'https://wa.me/?text=' + t + '%0A' + u,
      telegram: 'https://t.me/share/url?url=' + u + '&text=' + t,
      facebook: 'https://www.facebook.com/sharer/sharer.php?u=' + u,
      x: 'https://x.com/intent/post?text=' + t + '&url=' + u,
      email: 'mailto:?subject=' + t + '&body=' + t + '%0A' + u
    };
    menu.querySelectorAll('[data-app]').forEach(function (a) { a.href = links[a.dataset.app]; });
    menu.querySelector('.share-story').textContent = story.title;
    copyLabel.textContent = 'لنک کاپی کریں';
    menu.showModal();
  }

  document.addEventListener('click', async function (e) {
    var btn = e.target.closest('[data-share]');
    if (btn) return open(btn);
    // The dialog itself is only hit when the tap lands outside its box or on its padding
    if (e.target === menu) {
      var box = menu.getBoundingClientRect();
      if (e.clientY < box.top || e.clientY > box.bottom || e.clientX < box.left || e.clientX > box.right) menu.close();
    } else if (e.target.closest('[data-close], [data-app]')) {
      menu.close();
    } else if (e.target.closest('[data-copy]')) {
      try { await navigator.clipboard.writeText(story.url); copyLabel.textContent = 'کاپی ہو گیا'; }
      catch (err) { window.prompt('Copy this link', story.url); }
    } else if (e.target.closest('[data-more]')) {
      try { await navigator.share(story); menu.close(); }
      catch (err) { /* cancelled or refused: the menu stays open with the other choices */ }
    }
  });
})();
