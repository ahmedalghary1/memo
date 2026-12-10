const main = document.querySelector('.reference-home #main');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

if (main && 'IntersectionObserver' in window && !reducedMotion.matches) {
  const targets = main.querySelectorAll(`
    .shop-cover__tile,
    .shop-cover__service,
    .category-showcase__header,
    .category-showcase__track > li,
    .featured-collection > *,
    .home-offers .section-title,
    .home-offers__grid > *,
    .service-strip > div,
    .ref-products .section-title,
    .ref-products .product-card,
    .home-workshop__content > .btn,
    .home-workshop__media,
    .ref-newsletter > .shell > *,
    .instagram-strip .section-title,
    .instagram-strip > div:last-child > a
  `);

  const threshold = 0.08;
  const observer = new IntersectionObserver(entries => {
    let visibleIndex = 0;

    for (const { target, intersectionRatio } of entries) {
      if (intersectionRatio < threshold) continue;
      observer.unobserve(target);
      if (reducedMotion.matches || target.matches(':focus-within')) continue;

      target.style.setProperty('--home-enter-delay', `${Math.min(visibleIndex, 3) * 45}ms`);
      target.classList.add('is-home-entering');
      visibleIndex += 1;
    }
  }, { threshold, rootMargin: '0px 0px -24px' });

  targets.forEach(target => observer.observe(target));

  main.addEventListener('focusin', event => {
    event.target.closest('.is-home-entering')?.classList.remove('is-home-entering');
  });

  function clearEntrance(event) {
    if (event.animationName === 'home-enter') {
      event.target.classList.remove('is-home-entering');
    }
  }

  main.addEventListener('animationend', clearEntrance);
  main.addEventListener('animationcancel', clearEntrance);
}
