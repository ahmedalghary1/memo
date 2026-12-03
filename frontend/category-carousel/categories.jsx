import {createRoot} from 'react-dom/client';
import CircularCarousel from './CircularCarousel';
import './categories.css';

export function mount(section) {
  const rtl = document.documentElement.dir === 'rtl';
  const links = section.querySelectorAll('.category-rail__grid > a');
  const items = Array.from(links, link => ({
    src: link.querySelector('img').src,
    title: link.querySelector('strong').textContent.trim(),
    href: link.href
  }));
  const labels = {
    heading: section.querySelector('h2').textContent,
    carousel: rtl ? 'عرض دوّار' : 'carousel',
    slide: rtl ? 'قسم' : 'category',
    of: rtl ? 'من' : 'of'
  };
  const shop = links[0].querySelector('small').textContent;
  function controls({current, stepBy}) {
    return <div className="category-carousel-controls">
      <button type="button" aria-label={rtl ? 'القسم السابق' : 'Previous category'} onClick={() => stepBy(-1)}>{rtl ? '→' : '←'}</button>
      <a href={current.href}><strong>{current.title}</strong><small>{shop}</small></a>
      <button type="button" aria-label={rtl ? 'القسم التالي' : 'Next category'} onClick={() => stepBy(1)}>{rtl ? '←' : '→'}</button>
    </div>;
  }
  createRoot(section.querySelector('.category-carousel-mount')).render(
    <CircularCarousel items={items} labels={labels} preset="orbit" cardWidth={240}
      aspectRatio={1} gap={42} intro="none" autoplay="off" tilt={-8}
      fadeColor="var(--memo-cream)" depthFade={0.44} cornerRadius={120}
      fallbackImage={new URL(section.dataset.fallback, location.href).href}
      onItemClick={item => location.assign(item.href)} renderControls={controls}/>
  );
}
