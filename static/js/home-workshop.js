const copy = document.querySelector('[data-workshop-copy]');
const video = document.querySelector('.home-workshop__video');
const error = document.querySelector('.home-workshop__error');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

function showVideoError() {
  error.hidden = false;
}

video.addEventListener('error', showVideoError);
if (video.error) showVideoError();

if ('IntersectionObserver' in window) {
  const visibilityThreshold = 0.15;
  let videoSeen = false;

  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      const visible = entry.intersectionRatio >= visibilityThreshold;

      if (entry.target === copy) {
        if (!visible) continue;
        observer.unobserve(copy);
        if (!reducedMotion.matches) copy.classList.add('is-revealing');
        continue;
      }

      video.classList.toggle('is-in-view', visible);
      if (!visible || videoSeen) continue;
      videoSeen = true;

      if (!reducedMotion.matches && !video.error && video.paused && video.currentTime === 0) {
        video.play().catch(() => {
          // Native controls remain available if autoplay is blocked.
        });
      }
    }
  }, { threshold: visibilityThreshold });

  observer.observe(copy);
  observer.observe(video);
}
