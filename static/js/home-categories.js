const section = document.querySelector('[data-category-showcase]');
if (section) {
  const track = section.querySelector('[data-category-track]');
  const controls = section.querySelector('.category-showcase__controls');
  const [previous, next] = controls.querySelectorAll('button');
  const direction = getComputedStyle(track).direction === 'rtl' ? -1 : 1;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');

  function updateControls() {
    const limit = track.scrollWidth - track.clientWidth;
    const position = direction * track.scrollLeft;
    controls.hidden = limit < 2;
    previous.disabled = position <= 1;
    next.disabled = position >= limit - 1;
  }

  for (const button of [previous, next]) {
    button.addEventListener('click', () => {
      const stride = track.firstElementChild.getBoundingClientRect().width + parseFloat(getComputedStyle(track).columnGap);
      track.scrollBy({
        left: direction * Number(button.dataset.step) * stride,
        behavior: motion.matches ? 'instant' : 'smooth'
      });
    });
  }
  track.addEventListener('scroll', updateControls, {passive: true});
  new ResizeObserver(updateControls).observe(track);
  updateControls();
}
