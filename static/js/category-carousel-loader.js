const section = document.querySelector('[data-category-carousel]');
if (section && section.querySelectorAll('.category-rail__grid > a').length > 1) {
  const load = () => import(section.dataset.bundle).then(module => module.mount(section))
    .catch(error => console.error('Category carousel could not load', error));
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        observer.disconnect();
        load();
      }
    }, {rootMargin: '320px'});
    observer.observe(section);
  } else {
    load();
  }
}
