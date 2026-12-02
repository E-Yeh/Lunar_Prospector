const pacing = document.querySelector('#pacing');
pacing.addEventListener('change', () => {
  const original = pacing.value === '270';
  document.querySelectorAll('[data-time]').forEach(el => { el.textContent = original ? '1:00' : '0:45'; });
  document.querySelectorAll('[data-duration]').forEach(el => { el.textContent = original ? '1 MIN' : '45 SEC'; });
});

document.querySelector('#reload-app').addEventListener('click', () => {
  const frame = document.querySelector('#app-frame');
  frame.src = frame.src;
});

if ('IntersectionObserver' in window) {
  const links = [...document.querySelectorAll('nav a')];
  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      links.forEach(link => {
        if (link.hash === '#' + entry.target.id) link.setAttribute('aria-current', 'location');
        else link.removeAttribute('aria-current');
      });
    });
  }, { rootMargin: '-15% 0px -55% 0px', threshold: 0 });
  ['problem', 'system', 'demo', 'next'].forEach(id => observer.observe(document.getElementById(id)));
}
