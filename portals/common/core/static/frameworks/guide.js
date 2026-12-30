(() => {
  'use strict';
  const reader = document.querySelector('.fg-reader');
  const nav = reader.querySelector('aside nav');
  const search = reader.querySelector('input');
  const empty = reader.querySelector('.fg-empty');
  const select = document.createElement('select');
  select.setAttribute('aria-label', '选择章节');
  const chapters = Array.from(nav.querySelectorAll('a'), link => {
    const section = document.querySelector(link.hash);
    select.add(new Option(link.querySelector('span').textContent + ' · ' + link.lastChild.textContent, link.hash));
    return {link, section, text: section.textContent.toLowerCase()};
  });
  nav.before(select);
  search.parentElement.hidden = false;

  function filter() {
    const term = search.value.trim().toLowerCase();
    for (const {link, text} of chapters) link.hidden = !text.includes(term);
    empty.hidden = chapters.some(({link}) => !link.hidden);
    nav.classList.toggle('filtering', !!term);
    select.hidden = !!term;
  }

  function render() {
    const current = chapters.find(({link}) => link.hash === location.hash);
    const active = current || chapters[0];
    for (const chapter of chapters) {
      chapter.section.hidden = chapter !== active;
      if (chapter === active) chapter.link.setAttribute('aria-current', 'page');
      else chapter.link.removeAttribute('aria-current');
    }
    search.value = '';
    filter();
    select.value = active.link.hash;
    if (current) {
      const aside = reader.querySelector('aside');
      if (aside.scrollHeight > aside.clientHeight) {
        aside.scrollTop = active.link.offsetTop - aside.clientHeight / 2;
      }
      reader.scrollIntoView();
      active.section.focus({preventScroll:true});
    }
  }

  search.addEventListener('input', filter);
  search.addEventListener('keydown', event => {
    if (event.key === 'Enter') nav.querySelector('a:not([hidden])')?.click();
  });
  select.addEventListener('change', () => { location.hash = select.value; });
  reader.addEventListener('click', event => {
    if (event.target.closest('a')?.hash === location.hash && location.hash) {
      event.preventDefault();
      render();
    }
  });
  window.addEventListener('hashchange', render);
  render();

  const dialog = document.querySelector('#fg-modal');
  if (typeof dialog.showModal === 'function') {
    for (const open of document.querySelectorAll('[data-open]')) {
      const panel = document.querySelector(open.hash);
      dialog.append(panel);
      panel.querySelector('.fg-platform').hidden = false;
      const options = panel.querySelectorAll('[data-os]');
      function switchSystem(os) {
        for (const button of options) button.setAttribute('aria-pressed', String(button.dataset.os === os));
        for (const item of panel.querySelectorAll('[data-system]')) item.hidden = item.dataset.system !== os;
      }
      for (const button of options) button.addEventListener('click', () => switchSystem(button.dataset.os));
      switchSystem(/Windows/i.test(navigator.userAgent) ? 'ps1' : 'sh');
      open.addEventListener('click', event => {
        event.preventDefault();
        for (const item of dialog.querySelectorAll('.fg-obtain')) item.hidden = item !== panel;
        dialog.setAttribute('aria-labelledby', 'title-' + open.dataset.open);
        dialog.showModal();
        dialog.scrollTop = 0;
      });
    }
  }

  async function copy(code) {
    try {
      await navigator.clipboard.writeText(code.textContent);
      return true;
    } catch {
      const selection = window.getSelection();
      selection.selectAllChildren(code);
      try {
        if (document.execCommand('copy')) {
          selection.removeAllRanges();
          return true;
        }
      } catch { /* Leave the command selected for manual copying. */ }
      return false;
    }
  }

  for (const button of document.querySelectorAll('[data-copy]')) {
    const label = button.querySelector('span');
    label.setAttribute('aria-live', 'polite');
    button.hidden = false;
    let timer;
    button.addEventListener('click', async () => {
      const success = await copy(button.closest('.fg-code').querySelector('code'));
      button.dataset.result = success ? 'success' : 'error';
      label.textContent = success ? '已复制' : '请手动复制';
      clearTimeout(timer);
      timer = setTimeout(() => {
        delete button.dataset.result;
        label.textContent = '复制';
      }, 2200);
    });
  }
})();
