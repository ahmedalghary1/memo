const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
const smallScreen = matchMedia('(max-width: 640px)');

function setupRail(track, categories = false) {
  const controls = track.parentElement.querySelector('.category-showcase__controls');
  if (!controls) return;
  const [previous, next] = controls.querySelectorAll('button');
  const items = Array.from(track.children);
  const direction = getComputedStyle(track).direction === 'rtl' ? -1 : 1;
  let frame = 0;

  function update() {
    frame = 0;
    const limit = track.scrollWidth - track.clientWidth;
    const position = direction * track.scrollLeft;
    controls.hidden = limit < 2;
    previous.disabled = position <= 1;
    next.disabled = position >= limit - 1;
    if (categories) {
      const box = track.getBoundingClientRect();
      const center = box.left + box.width / 2;
      let nearest;
      let distance = Infinity;
      if (track.classList.contains('is-centered')) {
        for (const item of items) {
          const rect = item.getBoundingClientRect();
          const offset = Math.abs(rect.left + rect.width / 2 - center);
          if (offset < distance) { nearest = item; distance = offset; }
        }
      }
      items.forEach(item => item.classList.toggle('is-nearest', item === nearest));
    }
  }

  function resize() {
    if (categories) {
      const gap = parseFloat(getComputedStyle(track).columnGap);
      const width = items[0].getBoundingClientRect().width;
      track.classList.toggle('is-centered', smallScreen.matches && items.length * width + (items.length - 1) * gap > track.clientWidth);
    }
    update();
  }

  function move(step) {
    const stride = items[0].getBoundingClientRect().width + parseFloat(getComputedStyle(track).columnGap);
    track.scrollBy({left: direction * step * stride, behavior: reducedMotion.matches ? 'instant' : 'smooth'});
  }
  previous.addEventListener('click', () => move(-1));
  next.addEventListener('click', () => move(1));
  track.addEventListener('scroll', () => { if (!frame) frame = requestAnimationFrame(update); }, {passive: true});
  new ResizeObserver(resize).observe(track);
  resize();
}

const categories = document.querySelector('[data-category-track]');
if (categories) setupRail(categories, true);
const offers = document.querySelector('#home-offer-list');
if (offers) setupRail(offers);
