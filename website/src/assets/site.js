/* litchi-download · site interactions.
   Vanilla JS, no dependencies. All motion respects prefers-reduced-motion. */

(() => {
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const lang = (document.documentElement.lang || 'zh').toLowerCase().startsWith('zh') ? 'zh' : 'en';
  const t = (zh, en) => (lang === 'zh' ? zh : en);

  /* ---------- Nav state ---------- */
  const nav = document.querySelector('.nav');
  const onScroll = () => {
    if (nav) nav.classList.toggle('scrolled', window.scrollY > 24);
  };
  onScroll();
  window.addEventListener('scroll', onScroll, { passive: true });

  /* ---------- Mobile menu ---------- */
  const menuBtn = document.querySelector('.menu-btn');
  const mobileMenu = document.getElementById('mobile-menu');
  if (menuBtn && mobileMenu) {
    const setMenu = (open) => {
      menuBtn.setAttribute('aria-expanded', String(open));
      mobileMenu.hidden = !open;
    };
    menuBtn.addEventListener('click', () => setMenu(mobileMenu.hidden));
    mobileMenu.querySelectorAll('a').forEach((a) => a.addEventListener('click', () => setMenu(false)));
    document.addEventListener('click', (event) => {
      if (!mobileMenu.hidden && !event.target.closest('.nav-wrap')) setMenu(false);
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && !mobileMenu.hidden) {
        setMenu(false);
        menuBtn.focus();
      }
    });
    window.addEventListener('resize', () => {
      if (window.innerWidth > 980 && !mobileMenu.hidden) setMenu(false);
    }, { passive: true });
  }

  /* ---------- Docs sidebar drawer ---------- */
  const docsSidebar = document.getElementById('docs-sidebar');
  const docsToggle = document.querySelector('[data-docs-toggle]');
  const docsScrim = document.querySelector('[data-docs-scrim]');
  const isMobile = () => window.matchMedia('(max-width: 980px)').matches;
  let navReturnFocus = null;
  if (docsSidebar && docsToggle && docsScrim) {
    const setDocsNav = (open) => {
      document.body.classList.toggle('docs-nav-open', open);
      docsScrim.hidden = !open;
      docsToggle.setAttribute('aria-expanded', String(open));
      if (open) {
        navReturnFocus = document.activeElement;
        const first = docsSidebar.querySelector('a, button');
        if (first) first.focus();
      } else if (navReturnFocus && typeof navReturnFocus.focus === 'function') {
        navReturnFocus.focus();
      }
    };
    docsToggle.addEventListener('click', () => setDocsNav(!document.body.classList.contains('docs-nav-open')));
    docsScrim.addEventListener('click', () => setDocsNav(false));
    docsSidebar.querySelectorAll('[data-docs-close]').forEach((el) => el.addEventListener('click', () => setDocsNav(false)));
    docsSidebar.querySelectorAll('a').forEach((a) => a.addEventListener('click', () => {
      if (isMobile() && document.body.classList.contains('docs-nav-open')) setDocsNav(false);
    }));
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && document.body.classList.contains('docs-nav-open')) setDocsNav(false);
      if (event.key === 'Tab' && document.body.classList.contains('docs-nav-open') && isMobile()) {
        const focusables = Array.from(docsSidebar.querySelectorAll('a[href], button:not([disabled])'));
        if (!focusables.length) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    });
    window.addEventListener('resize', () => {
      if (!isMobile() && document.body.classList.contains('docs-nav-open')) setDocsNav(false);
    }, { passive: true });
  }

  /* ---------- Docs search dialog ---------- */
  const dialog = document.getElementById('search-dialog');
  if (dialog) {
    const input = document.getElementById('search-input');
    const results = document.getElementById('search-results');
    const closeBtn = dialog.querySelector('[data-search-close]');
    const openBtns = Array.from(document.querySelectorAll('[data-search-open]'));
    const form = dialog.querySelector('form');
    let index = null;
    let loading = null;

    const loadIndex = () => {
      if (index) return Promise.resolve(index);
      if (!loading) {
        loading = fetch('/assets/search-index.json')
          .then((res) => {
            if (!res.ok) throw new Error('search index unavailable');
            return res.json();
          })
          .then((data) => {
            index = data.filter((item) => item.lang === lang);
            return index;
          });
      }
      return loading;
    };

    const resultNode = (href, pageLabel, title, note) => {
      const a = document.createElement('a');
      a.className = 'search-result';
      a.href = href;
      const p = document.createElement('span');
      p.className = 'search-result-page';
      p.textContent = pageLabel;
      const strong = document.createElement('strong');
      strong.textContent = title;
      a.append(p, strong);
      if (note) {
        const small = document.createElement('small');
        small.textContent = note;
        a.appendChild(small);
      }
      a.addEventListener('click', () => dialog.close());
      return a;
    };

    const render = (rawQuery) => {
      results.textContent = '';
      if (!index) return;
      const query = rawQuery.trim().toLowerCase();
      if (!query) {
        const hint = document.createElement('p');
        hint.className = 'search-hint';
        hint.textContent = t('快速跳转', 'QUICK JUMP');
        results.appendChild(hint);
        index.forEach((page) => results.appendChild(resultNode(page.url, t('页面', 'PAGE'), page.navTitle, page.description)));
        return;
      }
      const scored = [];
      for (const page of index) {
        const haystack = `${page.title} ${page.navTitle} ${page.description}`.toLowerCase();
        if (haystack.includes(query)) {
          scored.push({ score: 5, href: page.url, page: page.navTitle, title: page.title, note: page.description });
        } else if ((page.body || '').toLowerCase().includes(query)) {
          scored.push({ score: 2, href: page.url, page: page.navTitle, title: page.title, note: page.description });
        }
        for (const heading of page.headings || []) {
          if (heading.text.toLowerCase().includes(query)) {
            scored.push({ score: 3, href: `${page.url}#${heading.id}`, page: page.navTitle, title: heading.text, note: page.title });
          }
        }
      }
      scored.sort((a, b) => b.score - a.score);
      if (!scored.length) {
        const empty = document.createElement('p');
        empty.className = 'search-empty';
        empty.textContent = t(`没有找到与“${rawQuery.trim()}”相关的内容。换个关键词试试。`, `No results for “${rawQuery.trim()}”. Try another keyword.`);
        results.appendChild(empty);
        return;
      }
      const hint = document.createElement('p');
      hint.className = 'search-hint';
      hint.textContent = t(`${scored.length} 个结果`, `${scored.length} RESULT${scored.length === 1 ? '' : 'S'}`);
      results.appendChild(hint);
      scored.slice(0, 14).forEach((item) => results.appendChild(resultNode(item.href, item.page, item.title, item.note)));
    };

    const openSearch = () => {
      if (dialog.open) return;
      dialog.showModal();
      input.value = '';
      render('');
      loadIndex()
        .then(() => render(input.value))
        .catch(() => {
          results.textContent = '';
          const error = document.createElement('p');
          error.className = 'search-empty';
          error.textContent = t('搜索索引暂时无法加载，请稍后刷新重试。', 'The search index could not be loaded. Please refresh and try again.');
          results.appendChild(error);
        });
      requestAnimationFrame(() => input.focus());
    };

    openBtns.forEach((btn) => btn.addEventListener('click', openSearch));
    if (closeBtn) closeBtn.addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', (event) => {
      if (event.target === dialog) dialog.close();
    });
    dialog.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        dialog.close();
      }
    });
    if (form) {
      form.addEventListener('submit', (event) => {
        event.preventDefault();
        const first = results.querySelector('a');
        if (first) first.click();
      });
    }
    if (input) input.addEventListener('input', () => render(input.value));
    document.addEventListener('keydown', (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        openSearch();
      }
    });
  }

  /* ---------- Code copy buttons ---------- */
  const fallbackCopy = (text) => {
    const area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.className = 'copy-fallback';
    document.body.appendChild(area);
    area.select();
    try { document.execCommand('copy'); } catch (e) { /* no-op */ }
    area.remove();
  };
  document.querySelectorAll('.doc-sheet pre').forEach((pre) => {
    const code = pre.querySelector('code');
    if (!code) return;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'copy-btn';
    btn.textContent = t('复制', 'Copy');
    btn.setAttribute('aria-label', t('复制代码', 'Copy code'));
    btn.addEventListener('click', async () => {
      const text = code.innerText;
      try {
        if (navigator.clipboard && window.isSecureContext) await navigator.clipboard.writeText(text);
        else fallbackCopy(text);
      } catch (e) {
        fallbackCopy(text);
      }
      btn.textContent = t('已复制', 'Copied');
      btn.classList.add('copied');
      clearTimeout(btn._copyTimer);
      btn._copyTimer = setTimeout(() => {
        btn.textContent = t('复制', 'Copy');
        btn.classList.remove('copied');
      }, 1600);
    });
    pre.appendChild(btn);
  });

  /* ---------- TOC active heading ---------- */
  const tocLinks = Array.from(document.querySelectorAll('.toc-list a[href^="#"]'));
  if (tocLinks.length) {
    const pairs = [];
    const seen = new Set();
    tocLinks.forEach((link) => {
      const id = decodeURIComponent(link.hash.slice(1));
      if (seen.has(id)) return;
      const el = document.getElementById(id);
      if (!el) return;
      seen.add(id);
      pairs.push({ id, link, el });
    });
    if (pairs.length) {
      let ticking = false;
      const update = () => {
        ticking = false;
        let currentId = '';
        for (const pair of pairs) {
          if (pair.el.getBoundingClientRect().top <= 150) currentId = pair.id;
          else break;
        }
        tocLinks.forEach((link) => {
          const on = link.hash.slice(1) === currentId;
          link.classList.toggle('is-active', on);
          if (on) link.setAttribute('aria-current', 'true');
          else link.removeAttribute('aria-current');
        });
      };
      const requestUpdate = () => {
        if (ticking) return;
        ticking = true;
        requestAnimationFrame(update);
      };
      update();
      window.addEventListener('scroll', requestUpdate, { passive: true });
      window.addEventListener('hashchange', requestUpdate);
    }
  }

  /* ---------- Reveal on scroll (progressive, never hides without JS) ---------- */
  const reveals = Array.from(document.querySelectorAll('.reveal'));
  if (reveals.length && !reduceMotion && 'IntersectionObserver' in window) {
    const pending = reveals.filter((el) => {
      const rect = el.getBoundingClientRect();
      return rect.top > window.innerHeight * 0.92;
    });
    pending.forEach((el) => el.classList.add('is-pending'));
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('in');
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08, rootMargin: '0px 0px -6% 0px' });
    pending.forEach((el) => observer.observe(el));
  }

  /* ---------- Hero pointer parallax ---------- */
  const parallax = document.querySelector('[data-parallax]');
  const stage = parallax ? parallax.querySelector('.orbit-stage') : null;
  if (parallax && stage && !reduceMotion && window.matchMedia('(pointer: fine)').matches) {
    let targetX = 0;
    let targetY = 0;
    let currentX = 0;
    let currentY = 0;
    let ticking = false;
    const animate = () => {
      currentX += (targetX - currentX) * 0.08;
      currentY += (targetY - currentY) * 0.08;
      stage.style.transform = `translate3d(${currentX.toFixed(2)}px, ${currentY.toFixed(2)}px, 0)`;
      if (Math.abs(targetX - currentX) > 0.05 || Math.abs(targetY - currentY) > 0.05) {
        requestAnimationFrame(animate);
      } else {
        ticking = false;
      }
    };
    const onMove = (event) => {
      const rect = parallax.getBoundingClientRect();
      targetX = ((event.clientX - rect.left) / rect.width - 0.5) * 12;
      targetY = ((event.clientY - rect.top) / rect.height - 0.5) * 8;
      if (!ticking) {
        ticking = true;
        requestAnimationFrame(animate);
      }
    };
    parallax.addEventListener('pointermove', onMove, { passive: true });
    parallax.addEventListener('pointerleave', () => {
      targetX = 0;
      targetY = 0;
      if (!ticking) {
        ticking = true;
        requestAnimationFrame(animate);
      }
    });
  }
})();
