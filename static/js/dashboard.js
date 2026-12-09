const themeToggle=document.querySelector('[data-dashboard-theme-toggle]');
const syncDashboardTheme=()=>{
  const light=document.documentElement.dataset.dashboardTheme==='light';
  themeToggle?.setAttribute('aria-label',light?'التبديل إلى الوضع الداكن':'التبديل إلى الوضع الفاتح');
  themeToggle?.setAttribute('aria-pressed',String(light));
  const label=themeToggle?.querySelector('[data-dashboard-theme-label]');
  if(label)label.textContent=light?'الوضع الداكن':'الوضع الفاتح';
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content',getComputedStyle(document.documentElement).getPropertyValue(light?'--color-primary':'--color-secondary').trim());
};
themeToggle?.addEventListener('click',()=>{
  const next=document.documentElement.dataset.dashboardTheme==='light'?'dark':'light';
  document.documentElement.dataset.dashboardTheme=next;
  try{localStorage.setItem('memo-dashboard-theme',next)}catch(e){}
  syncDashboardTheme();
});
syncDashboardTheme();

const menuButton=document.querySelector('.dash-menu');
const sidebar=document.querySelector('.dash-sidebar');
const scrim=document.querySelector('.dash-scrim');
const closeMenu=()=>{sidebar?.classList.remove('is-open');scrim?.classList.remove('is-open');menuButton?.setAttribute('aria-expanded','false');document.body.classList.remove('dash-locked')};
menuButton?.addEventListener('click',()=>{const opening=!sidebar.classList.contains('is-open');sidebar.classList.toggle('is-open',opening);scrim?.classList.toggle('is-open',opening);menuButton.setAttribute('aria-expanded',String(opening));document.body.classList.toggle('dash-locked',opening);if(opening)sidebar.querySelector('a')?.focus()});
scrim?.addEventListener('click',closeMenu);
sidebar?.addEventListener('keydown',event=>{if(event.key==='Escape'){closeMenu();menuButton?.focus()}});
addEventListener('resize',()=>{if(innerWidth>900)closeMenu()});

const navLinks=[...document.querySelectorAll('.dash-sidebar nav a')];
const activeLink=navLinks.sort((a,b)=>new URL(b.href).pathname.length-new URL(a.href).pathname.length).find(link=>{
  const path=new URL(link.href).pathname;
  return location.pathname===path||(path!=='/dashboard/'&&location.pathname.startsWith(path));
});
activeLink?.setAttribute('aria-current','page');
navLinks.forEach(link=>link.addEventListener('click',()=>{if(innerWidth<=900)closeMenu()}));

document.querySelectorAll('[data-collection-picker]').forEach(picker=>{
  const search=picker.querySelector('.collection-picker__search');
  const options=[...picker.querySelectorAll('.collection-picker__options label')];
  const empty=picker.querySelector('.collection-picker__empty');
  search?.addEventListener('input',()=>{
    const query=search.value.trim().toLocaleLowerCase('ar');
    let visible=0;
    options.forEach(label=>{
      const match=label.textContent.toLocaleLowerCase('ar').includes(query);
      label.parentElement.hidden=!match;
      if(match)visible++;
    });
    if(empty)empty.hidden=visible>0;
  });
});

const productEditor = document.querySelector('[data-product-editor]');
const builderColor = productEditor?.querySelector('[data-builder-color]');
const imageBatches = productEditor?.querySelector('[data-image-batches]');

function setupImageBatch(uploader) {
  const input = uploader.querySelector('input[type="file"]');
  const previews = uploader.querySelector('[data-image-previews]');
  const empty = uploader.querySelector('[data-image-empty]');
  const primary = uploader.querySelector('[name$="-primary_index"]');
  const hover = uploader.querySelector('[name$="-hover_index"]');
  const hoverSelect = uploader.querySelector('[data-batch-hover]');
  const hoverControl = uploader.querySelector('[data-batch-hover-control]');
  const fileLabel = uploader.querySelector('[data-file-label]');
  let previewUrls = [];

  function choosePrimary(index) {
    primary.value = index === null ? '' : String(index);
    previews.querySelectorAll('.color-image-preview span').forEach((badge, itemIndex) => {
      badge.textContent = itemIndex === index ? 'الصورة الرئيسية' : 'اجعلها الرئيسية';
    });
    if (hoverSelect.value === primary.value) hoverSelect.value = '';
    for (const option of hoverSelect.options) {
      option.disabled = option.value !== '' && option.value === primary.value;
    }
    hover.value = hoverSelect.value;
  }

  function renderPreviews() {
    previewUrls.forEach(URL.revokeObjectURL);
    previewUrls = [];
    previews.querySelectorAll('.color-image-preview').forEach(card => card.remove());
    while (hoverSelect.options.length > 1) hoverSelect.remove(1);
    hoverSelect.value = '';
    const files = [...input.files];
    empty.hidden = files.length > 0;
    hoverControl.hidden = files.length < 2;
    fileLabel.textContent = files.length ? `${files.length} صور مختارة` : 'اختر صورًا من جهازك';
    files.forEach((file, index) => {
      const url = URL.createObjectURL(file);
      previewUrls.push(url);
      const card = document.createElement('label');
      card.className = 'color-image-preview';
      const radio = document.createElement('input');
      radio.type = 'radio';
      radio.name = `${primary.name}-choice`;
      radio.checked = index === 0;
      radio.setAttribute('aria-label', `اجعل ${file.name} الصورة الرئيسية`);
      radio.addEventListener('change', () => choosePrimary(index));
      const image = document.createElement('img');
      image.src = url;
      image.alt = '';
      card.append(radio, image, document.createElement('span'));
      previews.append(card);
      hoverSelect.add(new Option(`${index + 1}. ${file.name}`, String(index)));
    });
    choosePrimary(files.length ? 0 : null);
  }

  input.addEventListener('change', renderPreviews);
  hoverSelect.addEventListener('change', () => { hover.value = hoverSelect.value; });
  uploader.querySelector('[data-remove-image-batch]').addEventListener('click', () => {
    input.value = '';
    renderPreviews();
    uploader.querySelector('[name$="-DELETE"]').checked = true;
    uploader.hidden = true;
    imageBatches.querySelector('[data-add-image-batch]').focus();
  });
  renderPreviews();
}

if (imageBatches) {
  const rows = imageBatches.querySelector('[data-batch-rows]');
  const template = imageBatches.querySelector('[data-batch-template]');
  const total = imageBatches.querySelector('[name="batch-TOTAL_FORMS"]');
  rows.querySelectorAll('[data-color-image-uploader]').forEach(setupImageBatch);
  imageBatches.querySelector('[data-add-image-batch]').addEventListener('click', () => {
    const index = Number(total.value);
    const usedColors = [...rows.querySelectorAll('[data-color-image-uploader]:not([hidden]) select[name$="-color"]')].map(select => select.value);
    rows.insertAdjacentHTML('beforeend', template.innerHTML.replaceAll('__prefix__', String(index)));
    total.value = String(index + 1);
    const uploader = rows.lastElementChild;
    setupImageBatch(uploader);
    const select = uploader.querySelector('select[name$="-color"]');
    if (!usedColors.includes(builderColor.value)) select.value = builderColor.value;
    select.focus();
  });
}

const colorDialog = document.querySelector('[data-color-dialog]');
if (colorDialog) {
  const form = colorDialog.querySelector('[data-quick-color-form]');
  const submit = form.querySelector('button[type="submit"]');
  const error = form.querySelector('[data-color-error]');
  const colorSelectors = 'select[name$="-color"], [data-builder-color]';

  productEditor.querySelector('[data-open-color-dialog]').addEventListener('click', () => colorDialog.showModal());
  form.querySelector('[data-close-color-dialog]').addEventListener('click', () => colorDialog.close());
  form.addEventListener('submit', async event => {
    event.preventDefault();
    submit.disabled = true;
    error.textContent = '';
    try {
      const response = await fetch(form.action, {method: 'POST', body: new FormData(form)});
      const result = await response.json();
      if (!response.ok) {
        error.textContent = Object.values(result.errors).flat().map(item => item.message).join(' ');
        return;
      }
      const selects = [...productEditor.querySelectorAll(colorSelectors)];
      productEditor.querySelectorAll('template').forEach(template => selects.push(...template.content.querySelectorAll(colorSelectors)));
      for (const select of selects) select.add(new Option(result.name, result.id));
      builderColor.value = result.id;
      builderColor.dispatchEvent(new Event('change'));
      const emptyBatch = [...imageBatches.querySelectorAll('[data-color-image-uploader]:not([hidden])')].find(batch =>
        !batch.querySelector('select[name$="-color"]').value && !batch.querySelector('input[type="file"]').files.length
      );
      if (emptyBatch) emptyBatch.querySelector('select[name$="-color"]').value = result.id;
      productEditor.querySelector('[data-color-status]').textContent = `تمت إضافة ${result.name} إلى قوائم الألوان.`;
      form.reset();
      colorDialog.close();
      builderColor.focus();
    } catch {
      error.textContent = 'تعذّر حفظ اللون. حاول مرة أخرى.';
    } finally {
      submit.disabled = false;
    }
  });
}

document.querySelectorAll('[data-formset]').forEach(section=>{
  const rows=section.querySelector('[data-form-rows]');
  const template=section.querySelector('template[data-empty-form]');
  const total=section.querySelector(`input[name="${section.dataset.formset}-TOTAL_FORMS"]`);
  const addForm=(values={})=>{
    const index=Number(total.value);
    const wrapper=document.createElement('div');
    wrapper.innerHTML=template.innerHTML.replaceAll('__prefix__',String(index)).trim();
    const row=wrapper.firstElementChild;
    row.classList.add('is-new');rows.append(row);total.value=String(index+1);
    Object.entries(values).forEach(([field,value])=>{const input=row.querySelector(`[name$="-${field}"]`);if(input){if(input.type==='checkbox')input.checked=Boolean(value);else input.value=String(value)}});
    return row;
  };
  section.querySelector('[data-add-form]')?.addEventListener('click',()=>{
    const row=addForm();row.querySelector('select,input:not([type="hidden"])')?.focus();
    row.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'center'});
  });
  rows?.addEventListener('change',event=>{
    if(!event.target.matches('input[name$="-DELETE"]'))return;
    event.target.closest('.editor-row')?.classList.toggle('is-deleted',event.target.checked);
  });
  if(section.dataset.formset==='images'){
    const colorField='[name$="-color"]';
    const productHoverField='[name$="-is_product_hover"]';
    const colorHoverField='[name$="-is_color_hover"]';
    rows.addEventListener('change',event=>{
      const field=event.target;
      if(!field.matches(`${productHoverField},${colorHoverField},${colorField}`))return;
      const row=field.closest('.editor-row');
      const color=row.querySelector(colorField).value;
      if(field.matches(colorField) && !color)row.querySelector(colorHoverField).checked=false;
      const selector=field.matches(productHoverField) ? productHoverField : colorHoverField;
      if(!row.querySelector(selector).checked)return;
      rows.querySelectorAll('.editor-row').forEach(other=>{
        if(other===row || (selector===colorHoverField && other.querySelector(colorField).value!==color))return;
        other.querySelector(selector).checked=false;
      });
    });
  }
  const builder=section.querySelector('[data-variant-builder]');
  if(builder){
    const color=builder.querySelector('[data-builder-color]'),sizePicker=builder.querySelector('[data-size-picker]'),sizes=[...builder.querySelectorAll('[data-builder-size]')],summary=builder.querySelector('[data-size-summary]'),stock=builder.querySelector('[data-builder-stock]'),message=builder.querySelector('[data-builder-message]');
    const syncBuilder=()=>{const selected=sizes.filter(input=>input.checked);summary.textContent=selected.length?selected.map(input=>input.dataset.name).join('، '):'اختر المقاسات';sizePicker.classList.toggle('is-disabled',!color.value);if(!color.value)sizePicker.removeAttribute('open')};
    color.addEventListener('change',syncBuilder);sizes.forEach(input=>input.addEventListener('change',syncBuilder));syncBuilder();
    sizePicker.addEventListener('click',event=>{if(!color.value){event.preventDefault();message.textContent='اختر اللون أولًا لعرض قائمة المقاسات.';color.focus()}});
    builder.querySelectorAll('[data-build-variants]').forEach(button=>button.addEventListener('click',()=>{
      const selected=button.dataset.buildVariants==='all'?sizes:sizes.filter(input=>input.checked);
      if(!color.value){message.textContent='اختر اللون أولًا.';color.focus();return}if(!selected.length){message.textContent='اختر مقاسًا واحدًا على الأقل.';sizePicker.open=true;return}
      const existing=new Set([...rows.querySelectorAll('.editor-row:not(.is-deleted)')].map(row=>`${row.querySelector('[name$="-color"]')?.value}|${row.querySelector('[name$="-size"]')?.value}`));let added=0;
      selected.forEach(size=>{const key=`${color.value}|${size.value}`;if(existing.has(key))return;addForm({color:color.value,size:size.value,stock_quantity:Math.max(0,Number(stock.value)||0),is_active:true,low_stock_threshold:3});existing.add(key);added++});
      message.textContent=added?`تمت إضافة ${added} من المقاسات للون ${color.selectedOptions[0].textContent}.`:'كل المقاسات المختارة مضافة بالفعل.';sizes.forEach(input=>input.checked=false);sizePicker.removeAttribute('open');syncBuilder();rows.lastElementChild?.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'center'});
    }));
  }
});
