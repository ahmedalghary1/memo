const copy = document.querySelector('.home-workshop__copy');
const showText = copy.querySelector('.home-workshop__show-text');
const title = copy.querySelector('#home-workshop-title');
const videos = document.querySelectorAll('.home-workshop__video');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

function typeWorkshopCopy() {
  const segmenter = typeof Intl.Segmenter === 'function'
    ? new Intl.Segmenter(document.documentElement.lang, { granularity: 'grapheme' })
    : null;
  const durations = [600, 1100, 560, 480];
  const lines = Array.from(copy.querySelectorAll('[data-workshop-type]'), (element, index) => {
    const text = element.textContent;
    const characters = segmenter
      ? Array.from(segmenter.segment(text), ({ segment }) => segment)
      : Array.from(text);

    const source = document.createElement('span');
    source.className = 'home-workshop__source';
    source.append(...element.childNodes);

    const overlay = document.createElement('span');
    overlay.className = 'home-workshop__typed';
    overlay.setAttribute('aria-hidden', 'true');

    const visible = document.createElement('span');
    const pending = document.createElement('span');
    pending.className = 'home-workshop__pending';
    pending.textContent = text;
    overlay.append(visible, pending);
    element.append(source, overlay);

    return { element, source, visible, pending, characters, duration: durations[index] ?? 650 };
  });

  const listeners = new AbortController();
  let frame;
  let active = 0;
  let startedAt;
  let previousCount = -1;

  function restore({ element, source }) {
    element.replaceChildren(...source.childNodes);
  }

  function finish() {
    const restoreFocus = document.activeElement === showText;
    cancelAnimationFrame(frame);
    for (const line of lines.slice(active)) restore(line);
    copy.classList.remove('is-writing');
    listeners.abort();
    showText.hidden = true;
    if (restoreFocus) title.focus({ preventScroll: true });
  }

  function write(now) {
    const line = lines[active];
    const progress = Math.max(0, Math.min((now - startedAt) / line.duration, 1));
    const count = Math.floor(progress * line.characters.length);

    if (now >= startedAt && count !== previousCount) {
      line.visible.classList.add('home-workshop__current');
      line.visible.textContent = line.characters.slice(0, count).join('');
      line.pending.textContent = line.characters.slice(count).join('');
      previousCount = count;
    }

    if (progress === 1) {
      restore(line);
      active += 1;
      startedAt = now + 65;
      previousCount = -1;
    }

    if (active === lines.length) {
      finish();
    } else {
      frame = requestAnimationFrame(write);
    }
  }

  function startWriting() {
    if (listeners.signal.aborted) return;
    startedAt = performance.now();
    frame = requestAnimationFrame(write);
  }

  const section = copy.closest('.home-workshop');
  const listenerOptions = { once: true, signal: listeners.signal };
  section.addEventListener('focusin', event => {
    if (event.target !== showText) finish();
  }, { signal: listeners.signal });
  copy.addEventListener('pointerdown', event => {
    if (!showText.contains(event.target)) finish();
  }, { signal: listeners.signal });
  showText.addEventListener('click', finish, listenerOptions);
  reducedMotion.addEventListener('change', finish, listenerOptions);
  showText.hidden = false;
  copy.classList.add('is-writing');
  const [logoEntrance] = copy.querySelector('.home-workshop__logo').getAnimations();
  if (logoEntrance) {
    logoEntrance.finished.then(startWriting, startWriting);
  } else {
    startWriting();
  }
}

for (const video of videos) {
  const error = video.parentElement.querySelector('.home-workshop__error');
  const showVideoError = () => { error.hidden = false; };
  video.addEventListener('error', showVideoError);
  if (video.error) showVideoError();
}

if ('IntersectionObserver' in window) {
  const visibilityThreshold = 0.15;
  let autoplayAttempted = false;

  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      const visible = entry.intersectionRatio >= visibilityThreshold;

      if (entry.target === copy) {
        if (!visible) continue;
        observer.unobserve(copy);
        if (!reducedMotion.matches && !copy.closest('.home-workshop').matches(':focus-within')) {
          typeWorkshopCopy();
        }
        continue;
      }

      entry.target.classList.toggle('is-in-view', visible);
      if (!visible || autoplayAttempted) continue;
      autoplayAttempted = true;
      if (reducedMotion.matches) continue;

      for (const video of videos) {
        if (video.error || !video.paused || video.currentTime !== 0) continue;
        video.play().catch(() => {
          // Native controls remain available if autoplay is blocked.
        });
      }
    }
  }, { threshold: visibilityThreshold });

  observer.observe(copy);
  videos.forEach(video => observer.observe(video));
}
