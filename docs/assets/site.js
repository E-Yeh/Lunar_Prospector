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
  ['problem', 'system', 'demo', 'benchmark', 'next', 'methods'].forEach(id => observer.observe(document.getElementById(id)));
}
