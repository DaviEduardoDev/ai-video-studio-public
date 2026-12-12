(() => {
  const PLATFORMS = ['threads', 'instagram', 'facebook', 'tiktok', 'kwai'];
  const PLATFORM_NAMES = {
    threads: 'Threads',
    instagram: 'Instagram',
    facebook: 'Facebook',
    tiktok: 'TikTok',
    kwai: 'Kwai',
  };
  const PLATFORM_SHORT = { threads: 'TH', instagram: 'IG', facebook: 'FB', tiktok: 'TK', kwai: 'KW' };
  const PLATFORM_CAP_LIMIT = { threads: 500, instagram: 2200, facebook: 5000, tiktok: 2200, kwai: 2200 };

  const nowBrtInit = new Date(Date.now() - 3 * 3600 * 1000);
  const state = {
    authenticated: false,
    activeTab: 'scheduled',
    activePlatform: 'all',
    searchQuery: '',
    posts: [],
    allPostsCache: [],
    counts: {},
    statusData: null,
    socialData: null,
    settingsData: null,
    cleanupCandidates: null,
    cloudinary: { enabled: false, cloud_name: '', upload_preset: '', destroy_enabled: false },
    calendarYear: nowBrtInit.getUTCFullYear(),
    calendarMonth: nowBrtInit.getUTCMonth(), // 0-indexed
    selectedCalendarDay: nowBrtInit.toISOString().slice(0, 10),
    confirmCallback: null,
    carouselUrls: [],
  };

  const els = {
    loginView: document.getElementById('login-view'),
    appView: document.getElementById('app-view'),
    loginForm: document.getElementById('login-form'),
    loginPassword: document.getElementById('login-password'),
    togglePwBtn: document.getElementById('toggle-pw-btn'),
    loginError: document.getElementById('login-error'),
    loginSubmit: document.getElementById('login-submit'),
    pillThreads: document.getElementById('pill-threads'),
    pillInstagram: document.getElementById('pill-instagram'),
    pillFacebook: document.getElementById('pill-facebook'),
    pillTiktok: document.getElementById('pill-tiktok'),
    pillKwai: document.getElementById('pill-kwai'),
    tokenDays: document.getElementById('token-days'),
    refreshTokenBtn: document.getElementById('refresh-token-btn'),
    workerDot: document.getElementById('worker-dot'),
    workerStatusText: document.getElementById('worker-status-text'),
    newPostBtn: document.getElementById('new-post-btn'),
    logoutBtn: document.getElementById('logout-btn'),
    kpiScheduled: document.getElementById('kpi-scheduled'),
    kpiReminderSent: document.getElementById('kpi-reminder-sent'),
    kpiPublished: document.getElementById('kpi-published'),
    kpiPaused: document.getElementById('kpi-paused'),
    kpiFailed: document.getElementById('kpi-failed'),
    nextPlatform: document.getElementById('next-platform'),
    nextTitle: document.getElementById('next-title'),
    nextTime: document.getElementById('next-time'),
    tabsNav: document.getElementById('tabs-nav'),
    platFilterGroup: document.getElementById('plat-filter-group'),
    searchInput: document.getElementById('search-input'),
    reloadBtn: document.getElementById('reload-btn'),
    postsGrid: document.getElementById('posts-grid'),
    calendarPanel: document.getElementById('calendar-panel'),
    socialPanel: document.getElementById('social-panel'),
    logsPanel: document.getElementById('logs-panel'),
    configPanel: document.getElementById('config-panel'),
    postModal: document.getElementById('post-modal'),
    modalTitle: document.getElementById('modal-title'),
    modalCloseBtn: document.getElementById('modal-close-btn'),
    modalCancelBtn: document.getElementById('modal-cancel-btn'),
    modalSaveBtn: document.getElementById('modal-save-btn'),
    modalError: document.getElementById('modal-error'),
    postForm: document.getElementById('post-form'),
    formPostId: document.getElementById('form-post-id'),
    formEditPlatform: document.getElementById('form-edit-platform'),
    multiPlatformsWrap: document.getElementById('multi-platforms-wrap'),
    adaptCtaBtn: document.getElementById('adapt-cta-btn'),
    editPlatformRow: document.getElementById('edit-platform-row'),
    editPlatformBadge: document.getElementById('edit-platform-badge'),
    formTitle: document.getElementById('form-title'),
    formCutId: document.getElementById('form-cut-id'),
    formMediaType: document.getElementById('form-media-type'),
    singleDueWrap: document.getElementById('single-due-wrap'),
    formDueBrt: document.getElementById('form-due-brt'),
    igFeedToggleWrap: document.getElementById('ig-feed-toggle-wrap'),
    formShareToFeed: document.getElementById('form-share-to-feed'),
    videoUrlField: document.getElementById('video-url-field'),
    coverUrlField: document.getElementById('cover-url-field'),
    imageUrlField: document.getElementById('image-url-field'),
    carouselUrlsField: document.getElementById('carousel-urls-field'),
    formVideoUrl: document.getElementById('form-video-url'),
    formCoverUrl: document.getElementById('form-cover-url'),
    formImageUrl: document.getElementById('form-image-url'),
    carouselUrlInput: document.getElementById('carousel-url-input'),
    carouselAddUrlBtn: document.getElementById('carousel-add-url-btn'),
    carouselSlidesList: document.getElementById('carousel-slides-list'),
    carouselCountBadge: document.getElementById('carousel-count-badge'),
    singleCaptionWrap: document.getElementById('single-caption-wrap'),
    formCaption: document.getElementById('form-caption'),
    captionCounter: document.getElementById('caption-counter'),
    multiTargetsContainer: document.getElementById('multi-targets-container'),
    cloudinaryUploadWrap: document.getElementById('cloudinary-upload-wrap'),
    cloudinaryFileInput: document.getElementById('cloudinary-file-input'),
    cloudinaryCoverWrap: document.getElementById('cloudinary-cover-wrap'),
    cloudinaryCoverInput: document.getElementById('cloudinary-cover-input'),
    cloudinaryImageWrap: document.getElementById('cloudinary-image-wrap'),
    cloudinaryImageInput: document.getElementById('cloudinary-image-input'),
    cloudinaryCarouselWrap: document.getElementById('cloudinary-carousel-wrap'),
    cloudinaryCarouselInput: document.getElementById('cloudinary-carousel-input'),
    uploadProgressWrap: document.getElementById('upload-progress-wrap'),
    uploadProgressBar: document.getElementById('upload-progress-bar'),
    confirmModal: document.getElementById('confirm-modal'),
    confirmTitle: document.getElementById('confirm-title'),
    confirmBody: document.getElementById('confirm-body'),
    confirmInputWrap: document.getElementById('confirm-input-wrap'),
    confirmInputLabel: document.getElementById('confirm-input-label'),
    confirmInput: document.getElementById('confirm-input'),
    confirmCancelBtn: document.getElementById('confirm-cancel-btn'),
    confirmOkBtn: document.getElementById('confirm-ok-btn'),
    toastRoot: document.getElementById('toast-root'),
  };

  function toast(message, type = 'ok') {
    const node = document.createElement('div');
    node.className = `toast ${type}`;
    node.textContent = message;
    els.toastRoot.appendChild(node);
    setTimeout(() => node.remove(), 4500);
  }

  async function api(path, options = {}) {
    const resp = await fetch(path, {
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
      ...options,
    });
    if (resp.status === 401 && !path.includes('/api/auth/')) {
      showLogin();
      throw new Error('Sessão expirada. Faça login novamente.');
    }
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || `Erro HTTP ${resp.status}`);
    }
    return data;
  }

  function utcToBrtDate(utcIso) {
    if (!utcIso) return null;
    const ms = new Date(utcIso).getTime();
    if (Number.isNaN(ms)) return null;
    return new Date(ms - 3 * 3600 * 1000);
  }

  function utcToBrtYmd(utcIso) {
    const d = utcToBrtDate(utcIso);
    if (!d) return '';
    return d.toISOString().slice(0, 10);
  }

  function utcToBrtHm(utcIso) {
    const d = utcToBrtDate(utcIso);
    if (!d) return '';
    return d.toISOString().slice(11, 16);
  }

  function cloudinaryVideoPoster(videoUrl) {
    if (!videoUrl || !videoUrl.includes('res.cloudinary.com/') || !videoUrl.includes('/video/upload/')) {
      return null;
    }
    return videoUrl
      .replace('/video/upload/', '/video/upload/so_0,w_540,f_jpg,q_auto/')
      .replace(/\.(mp4|mov|webm)(\?.*)?$/i, '.jpg$2');
  }

  function formatUtcToBrtInputValue(utcIso, defaultDateYmd = null, offsetMinutes = 0) {
    if (!utcIso) {
      let baseYmd = defaultDateYmd;
      if (!baseYmd) {
        const tomorrow = new Date(Date.now() + 86400000 - 3 * 3600 * 1000);
        baseYmd = tomorrow.toISOString().slice(0, 10);
      }
      const base = new Date(`${baseYmd}T19:00:00-03:00`).getTime() + offsetMinutes * 60000;
      const shifted = new Date(base - 3 * 3600 * 1000);
      return shifted.toISOString().slice(0, 16);
    }
    const brt = utcToBrtDate(utcIso);
    return brt ? brt.toISOString().slice(0, 16) : '';
  }

  function brtInputValueToUtcIso(val) {
    if (!val) return null;
    const d = new Date(`${val}:00-03:00`);
    return d.toISOString().replace('.000Z', 'Z');
  }

  function relativeFromUtc(utcIso) {
    if (!utcIso) return '';
    const diffMs = new Date(utcIso).getTime() - Date.now();
    const absMin = Math.round(Math.abs(diffMs) / 60000);
    if (absMin < 60) {
      return diffMs >= 0 ? `em ${absMin} min` : `há ${absMin} min`;
    }
    const hrs = Math.round(absMin / 60);
    if (hrs < 48) {
      return diffMs >= 0 ? `em ${hrs}h` : `há ${hrs}h`;
    }
    const days = Math.round(hrs / 24);
    return diffMs >= 0 ? `em ${days}d` : `há ${days}d`;
  }

  function statusLabel(st, post = null) {
    if (st === 'retrying' && post) {
      return `Retry ${post.retry_count || 1}/${post.max_retries || 3}`;
    }
    const map = {
      scheduled: 'Agendado',
      reminder_sent: 'Lembrete enviado',
      retrying: 'Reagendado',
      publishing: 'Publicando...',
      published: 'Publicado',
      paused: 'Pausado',
      failed: 'Falhou',
    };
    return map[st] || st;
  }

  function showLogin() {
    state.authenticated = false;
    els.appView.classList.add('hidden');
    els.loginView.classList.remove('hidden');
    els.loginPassword.focus();
  }

  function showApp() {
    state.authenticated = true;
    els.loginView.classList.add('hidden');
    els.appView.classList.remove('hidden');
  }

  function hideAllMainPanels() {
    els.postsGrid.classList.add('hidden');
    els.calendarPanel.classList.add('hidden');
    els.socialPanel.classList.add('hidden');
    els.logsPanel.classList.add('hidden');
    els.configPanel.classList.add('hidden');
  }

  function setConnPill(el, name, info) {
    if (info && info.connected) {
      el.textContent = `${name}: OK`;
      el.className = 'conn-pill ok';
      el.title = info.username ? `@${info.username}` : (info.name || 'Conectado');
    } else {
      el.textContent = `${name}: Erro`;
      el.className = 'conn-pill err';
      el.title = (info && info.error) || 'Desconectado';
    }
  }

  function renderTopAndKpis() {
    const s = state.statusData || {};
    const wk = s.worker || {};
    const cnt = state.counts || {};

    setConnPill(els.pillThreads, 'Threads', s.threads);
    setConnPill(els.pillInstagram, 'IG', s.instagram);
    setConnPill(els.pillFacebook, 'FB', s.facebook);
    setConnPill(els.pillTiktok, 'TikTok', s.tiktok);
    if (els.pillKwai) {
      const kw = s.kwai || {};
      els.pillKwai.textContent = kw.whatsapp_ready === false ? 'Kwai: Manual (WA off)' : 'Kwai: Manual';
      els.pillKwai.className = kw.connected ? 'conn-pill ok' : 'conn-pill err';
      els.pillKwai.title = `@${kw.username || 'bearpixelbr'} · Entrega manual (WhatsApp)`;
    }

    const th = s.threads || {};
    if (typeof th.days_remaining === 'number') {
      els.tokenDays.textContent = `${Math.max(0, Math.round(th.days_remaining))}d`;
    } else {
      els.tokenDays.textContent = '--';
    }

    if (wk.running) {
      els.workerDot.className = 'pulse-dot';
      els.workerStatusText.textContent = wk.last_check_brt
        ? `Worker OK (${wk.last_check_brt.slice(11, 16)})`
        : 'Worker ativo';
    } else {
      els.workerDot.className = 'pulse-dot off';
      els.workerStatusText.textContent = 'Worker parado';
    }

    els.kpiScheduled.textContent = (cnt.scheduled ?? 0) + (cnt.retrying ?? 0);
    if (els.kpiReminderSent) {
      els.kpiReminderSent.textContent = cnt.reminder_sent ?? 0;
    }
    els.kpiPublished.textContent = cnt.published ?? 0;
    els.kpiPaused.textContent = cnt.paused ?? 0;
    els.kpiFailed.textContent = cnt.failed ?? 0;

    const nxt = cnt.next_post;
    if (nxt) {
      const plat = nxt.platform || 'threads';
      els.nextPlatform.textContent = PLATFORM_NAMES[plat] || plat;
      els.nextPlatform.className = `plat-pill plat-${plat}`;
      const dueRef = nxt.next_retry_at_utc || nxt.due_at_utc;
      const dueBrt = nxt.next_retry_at_brt || nxt.due_at_brt || '';
      els.nextTitle.textContent = `${nxt.title} (${nxt.cut_id})`;
      els.nextTime.textContent = `${dueBrt} · ${relativeFromUtc(dueRef)}`;
    } else {
      els.nextPlatform.className = 'plat-pill hidden';
      els.nextTitle.textContent = 'Nenhum corte agendado na fila';
      els.nextTime.textContent = '--';
    }

    const cldEnabled = Boolean(state.cloudinary.enabled);
    els.cloudinaryUploadWrap.classList.toggle('hidden', !cldEnabled);
    els.cloudinaryCoverWrap.classList.toggle('hidden', !cldEnabled);
    els.cloudinaryImageWrap.classList.toggle('hidden', !cldEnabled);
    els.cloudinaryCarouselWrap.classList.toggle('hidden', !cldEnabled);
  }

  async function refreshAll() {
    if (!state.authenticated) return;
    const isQueueTab = ['scheduled', 'reminder_sent', 'published', 'paused', 'failed', 'all'].includes(state.activeTab);
    els.platFilterGroup.classList.toggle('hidden', ['logs', 'config'].includes(state.activeTab));
    els.searchInput.classList.toggle('hidden', !isQueueTab);

    try {
      const apiStatus = isQueueTab ? state.activeTab : 'all';
      const [statusData, postsRes] = await Promise.all([
        api('/api/status'),
        api(`/api/posts?status=${encodeURIComponent(apiStatus)}&platform=${encodeURIComponent(state.activePlatform)}&q=${encodeURIComponent(isQueueTab ? state.searchQuery : '')}`),
      ]);
      state.statusData = statusData;
      state.cloudinary = statusData.cloudinary || { enabled: false };
      state.posts = postsRes.posts || [];
      if (!isQueueTab) {
        state.allPostsCache = postsRes.posts || [];
      }
      state.counts = postsRes.counts || statusData.counts || {};
      renderTopAndKpis();

      if (state.activeTab === 'logs') {
        await loadAndRenderLogs();
      } else if (state.activeTab === 'calendar') {
        await loadAndRenderCalendar();
      } else if (state.activeTab === 'social') {
        await loadAndRenderSocial(false);
      } else if (state.activeTab === 'config') {
        await loadAndRenderConfig();
      } else {
        renderPosts();
      }
    } catch (err) {
      toast(err.message, 'err');
    }
  }

  function openConfirmManualModal(p) {
    const plat = p.platform || 'kwai';
    const platName = PLATFORM_NAMES[plat] || plat;
    confirmAction(
      `Confirmar publicação no ${platName}?`,
      `Marcar "${p.title}" (${p.cut_id}) como publicado após postar manualmente no app ${platName}.`,
      async (permalinkRaw) => {
        const cleanLink = (permalinkRaw || '').trim();
        await api(`/api/posts/${p.id}/confirm-posted`, {
          method: 'POST',
          body: JSON.stringify({ permalink: cleanLink || null }),
        });
        toast(`"${p.cut_id}" confirmado como publicado no ${platName}!`);
        await refreshAll();
      },
      {
        inputLabel: `Link do post no ${platName} (opcional)`,
        inputPlaceholder: 'https://www.kwai.com/...',
      }
    );
  }

  function renderPosts() {
    hideAllMainPanels();
    els.postsGrid.classList.remove('hidden');
    els.postsGrid.innerHTML = '';

    if (!state.posts.length) {
      const empty = document.createElement('div');
      empty.className = 'empty-state';
      empty.textContent = 'Nenhum item encontrado nesta aba.';
      els.postsGrid.appendChild(empty);
      return;
    }

    for (const p of state.posts) {
      const plat = p.platform || 'threads';
      const isManual = p.delivery_mode === 'manual' || plat === 'kwai';
      const card = document.createElement('article');
      card.className = 'post-card';

      const head = document.createElement('div');
      head.className = 'post-head';

      const pills = document.createElement('div');
      pills.className = 'pill-row';
      const platPill = document.createElement('span');
      platPill.className = `plat-pill plat-${plat}`;
      platPill.textContent = PLATFORM_NAMES[plat] || plat;
      const stPill = document.createElement('span');
      stPill.className = `status-pill st-${p.status}`;
      stPill.textContent = statusLabel(p.status, p);
      const cutPill = document.createElement('span');
      cutPill.className = 'cut-pill';
      cutPill.textContent = p.cut_id;
      pills.append(platPill, stPill, cutPill);
      if (isManual) {
        const manPill = document.createElement('span');
        manPill.className = 'cut-pill';
        manPill.textContent = 'Manual';
        pills.appendChild(manPill);
      }
      if (p.media_type === 'CAROUSEL' && Array.isArray(p.image_urls) && p.image_urls.length) {
        const carPill = document.createElement('span');
        carPill.className = 'cut-pill';
        carPill.textContent = `CAROUSEL · ${p.image_urls.length} slides`;
        pills.appendChild(carPill);
      }

      const dateBox = document.createElement('div');
      dateBox.className = 'post-date';
      if (p.status === 'published') {
        dateBox.textContent = p.published_at_brt || p.due_at_brt || '--';
      } else if (p.status === 'reminder_sent') {
        dateBox.textContent = p.reminder_sent_at_brt ? `Lembrete: ${p.reminder_sent_at_brt}` : (p.due_at_brt || '--');
      } else if (p.status === 'retrying' && p.next_retry_at_brt) {
        dateBox.textContent = `Retry: ${p.next_retry_at_brt}`;
      } else {
        const rel = p.due_at_utc ? ` (${relativeFromUtc(p.due_at_utc)})` : '';
        dateBox.textContent = `${p.due_at_brt || 'Sem horário'}${rel}`;
      }
      head.append(pills, dateBox);

      const title = document.createElement('h3');
      title.className = 'post-title';
      title.textContent = p.title;
      card.append(head, title);

      if (p.media_type === 'VIDEO' && p.video_url) {
        const media = document.createElement('div');
        media.className = 'media-box';
        const vid = document.createElement('video');
        vid.controls = true;
        vid.preload = 'none';
        vid.playsInline = true;
        const posterUrl = p.cover_url || cloudinaryVideoPoster(p.video_url);
        if (posterUrl) {
          vid.poster = posterUrl;
        }
        vid.src = p.video_url;
        media.appendChild(vid);
        card.appendChild(media);
      } else if (p.media_type === 'IMAGE' && p.image_url) {
        const media = document.createElement('div');
        media.className = 'media-box';
        const img = document.createElement('img');
        img.src = p.image_url;
        img.alt = p.title;
        media.appendChild(img);
        card.appendChild(media);
      } else if (p.media_type === 'CAROUSEL' && Array.isArray(p.image_urls) && p.image_urls.length) {
        const media = document.createElement('div');
        media.className = 'media-box carousel-media-box';
        const strip = document.createElement('div');
        strip.className = 'carousel-preview-strip';
        p.image_urls.forEach((slideUrl, sIdx) => {
          const item = document.createElement('div');
          item.className = 'carousel-preview-item';
          const img = document.createElement('img');
          img.src = slideUrl;
          img.alt = `${p.title} slide ${sIdx + 1}`;
          img.loading = 'lazy';
          const badge = document.createElement('span');
          badge.className = 'carousel-slide-badge';
          badge.textContent = `${sIdx + 1}/${p.image_urls.length}`;
          item.append(img, badge);
          strip.appendChild(item);
        });
        media.appendChild(strip);
        card.appendChild(media);
      }

      if (p.cover_url) {
        const strip = document.createElement('div');
        strip.className = 'cover-preview-strip';
        const thumb = document.createElement('img');
        thumb.src = p.cover_url;
        thumb.alt = 'Capa personalizada';
        const lbl = document.createElement('span');
        lbl.textContent = 'Capa 9:16 configurada (JPG auto no Instagram)';
        strip.append(thumb, lbl);
        card.appendChild(strip);
      }

      const cap = document.createElement('pre');
      cap.className = 'post-caption';
      cap.textContent = p.caption;
      card.appendChild(cap);

      if (p.status === 'reminder_sent') {
        const remBox = document.createElement('div');
        remBox.className = 'reminder-box';
        const remMsg = document.createElement('span');
        remMsg.textContent = `Lembrete WhatsApp enviado em ${p.reminder_sent_at_brt || '--'}. Poste no app ${PLATFORM_NAMES[plat] || plat} e confirme abaixo.`;
        remBox.appendChild(remMsg);
        if (p.video_url) {
          const dlLink = document.createElement('a');
          dlLink.href = p.video_url;
          dlLink.target = '_blank';
          dlLink.rel = 'noopener noreferrer';
          dlLink.textContent = '📥 Baixar vídeo (Cloudinary)';
          remBox.appendChild(dlLink);
        }
        card.appendChild(remBox);
      } else if (p.status === 'retrying') {
        const rbox = document.createElement('div');
        rbox.className = 'retry-box';
        rbox.textContent = `Tentativa ${p.retry_count}/${p.max_retries} agendada para ${p.next_retry_at_brt || 'em breve'}. Último aviso: ${p.error_message || '--'}`;
        card.appendChild(rbox);
      } else if (p.status === 'failed' && p.error_message) {
        const err = document.createElement('div');
        err.className = 'error-box';
        err.textContent = `Erro: ${p.error_message}`;
        card.appendChild(err);
      }

      const actions = document.createElement('div');
      actions.className = 'post-actions';

      if (p.status === 'published' && p.permalink) {
        const link = document.createElement('a');
        link.href = p.permalink;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.className = 'btn btn-sm btn-success';
        link.textContent = `Abrir no ${PLATFORM_NAMES[plat] || plat}`;
        actions.appendChild(link);
      }

      if (p.status === 'reminder_sent') {
        const confirmBtn = document.createElement('button');
        confirmBtn.type = 'button';
        confirmBtn.className = 'btn btn-sm btn-success';
        confirmBtn.textContent = 'Confirmar publicação';
        confirmBtn.onclick = () => openConfirmManualModal(p);

        const copyCapBtn = document.createElement('button');
        copyCapBtn.type = 'button';
        copyCapBtn.className = 'btn btn-sm btn-secondary';
        copyCapBtn.textContent = 'Copiar legenda';
        copyCapBtn.onclick = async () => {
          try {
            await navigator.clipboard.writeText(p.caption || '');
            toast('Legenda copiada!');
          } catch {
            toast('Não foi possível copiar automaticamente.', 'err');
          }
        };

        const resendBtn = document.createElement('button');
        resendBtn.type = 'button';
        resendBtn.className = 'btn btn-sm btn-primary';
        resendBtn.textContent = 'Reenviar lembrete';
        resendBtn.onclick = () => confirmAction(
          `Reenviar lembrete no WhatsApp?`,
          `Enviar novamente o vídeo e a legenda de "${p.title}" para o WhatsApp configurado.`,
          async () => {
            resendBtn.disabled = true;
            resendBtn.textContent = 'Enviando...';
            try {
              await api(`/api/posts/${p.id}/publish-now`, { method: 'POST' });
              toast(`Lembrete de "${p.cut_id}" reenviado no WhatsApp!`);
              await refreshAll();
            } catch (e) {
              toast(e.message, 'err');
              await refreshAll();
            }
          }
        );

        const editBtn = document.createElement('button');
        editBtn.type = 'button';
        editBtn.className = 'btn btn-sm btn-ghost';
        editBtn.textContent = 'Editar';
        editBtn.onclick = () => openPostModal(p);

        actions.append(confirmBtn, copyCapBtn, resendBtn, editBtn);
      } else if (p.status !== 'published' && p.status !== 'publishing') {
        const editBtn = document.createElement('button');
        editBtn.type = 'button';
        editBtn.className = 'btn btn-sm btn-secondary';
        editBtn.textContent = 'Editar / Reagendar';
        editBtn.onclick = () => openPostModal(p);

        const pubNowBtn = document.createElement('button');
        pubNowBtn.type = 'button';
        pubNowBtn.className = 'btn btn-sm btn-primary';
        if (isManual) {
          pubNowBtn.textContent = 'Enviar lembrete agora';
          pubNowBtn.onclick = () => confirmAction(
            `Enviar lembrete no WhatsApp agora?`,
            `O lembrete do vídeo "${p.title}" com link + legenda será enviado para o WhatsApp configurado.`,
            async () => {
              pubNowBtn.disabled = true;
              pubNowBtn.textContent = 'Enviando...';
              try {
                await api(`/api/posts/${p.id}/publish-now`, { method: 'POST' });
                toast(`Lembrete de "${p.cut_id}" enviado no WhatsApp!`);
                await refreshAll();
              } catch (e) {
                toast(e.message, 'err');
                await refreshAll();
              }
            }
          );
        } else {
          pubNowBtn.textContent = p.status === 'failed' ? 'Tentar agora' : 'Publicar agora';
          pubNowBtn.onclick = () => confirmAction(
            `Publicar agora no ${PLATFORM_NAMES[plat] || plat}?`,
            `O corte "${p.title}" será enviado imediatamente para o ${PLATFORM_NAMES[plat] || plat}.`,
            async () => {
              pubNowBtn.disabled = true;
              pubNowBtn.textContent = 'Publicando...';
              try {
                await api(`/api/posts/${p.id}/publish-now`, { method: 'POST' });
                toast(`"${p.cut_id}" publicado no ${PLATFORM_NAMES[plat] || plat}!`);
                await refreshAll();
              } catch (e) {
                toast(e.message, 'err');
                await refreshAll();
              }
            }
          );
        }

        const toggleBtn = document.createElement('button');
        toggleBtn.type = 'button';
        toggleBtn.className = 'btn btn-sm btn-ghost';
        if (p.status === 'paused' || p.status === 'failed' || p.status === 'retrying') {
          toggleBtn.textContent = 'Retomar fila';
          toggleBtn.onclick = () => patchStatus(p.id, 'scheduled', `"${p.cut_id}" recolocado na fila.`);
        } else {
          toggleBtn.textContent = 'Pausar';
          toggleBtn.onclick = () => patchStatus(p.id, 'paused', `"${p.cut_id}" pausado.`);
        }

        actions.append(editBtn, pubNowBtn, toggleBtn);
      }

      if (p.status !== 'publishing') {
        const delBtn = document.createElement('button');
        delBtn.type = 'button';
        delBtn.className = 'btn btn-sm btn-danger';
        delBtn.textContent = 'Excluir';
        delBtn.onclick = () => confirmAction(
          'Excluir item da fila?',
          `Remover "${p.title}" (${p.cut_id} · ${PLATFORM_NAMES[plat] || plat}) deste painel?`,
          async () => {
            await api(`/api/posts/${p.id}`, { method: 'DELETE' });
            toast(`"${p.cut_id}" removido.`);
            await refreshAll();
          }
        );
        actions.appendChild(delBtn);
      }

      card.appendChild(actions);
      els.postsGrid.appendChild(card);
    }
  }

  async function patchStatus(postId, nextStatus, okMsg) {
    try {
      await api(`/api/posts/${postId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status: nextStatus }),
      });
      toast(okMsg);
      await refreshAll();
    } catch (e) {
      toast(e.message, 'err');
    }
  }

  // -------------------------------------------------------------------
  // Calendar View
  // -------------------------------------------------------------------

  async function loadAndRenderCalendar() {
    hideAllMainPanels();
    els.calendarPanel.classList.remove('hidden');
    els.calendarPanel.innerHTML = '';

    const monthNames = [
      'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
      'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro',
    ];
    const weekdays = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'];

    const header = document.createElement('div');
    header.className = 'cal-header';
    const hTitle = document.createElement('h2');
    hTitle.textContent = `${monthNames[state.calendarMonth]} ${state.calendarYear} (Horário BRT)`;

    const nav = document.createElement('div');
    nav.className = 'cal-nav';
    const prevBtn = document.createElement('button');
    prevBtn.className = 'btn btn-sm btn-secondary';
    prevBtn.textContent = '← Anterior';
    prevBtn.onclick = () => {
      state.calendarMonth -= 1;
      if (state.calendarMonth < 0) {
        state.calendarMonth = 11;
        state.calendarYear -= 1;
      }
      loadAndRenderCalendar();
    };
    const todayBtn = document.createElement('button');
    todayBtn.className = 'btn btn-sm btn-ghost';
    todayBtn.textContent = 'Hoje';
    todayBtn.onclick = () => {
      const nowBrt = new Date(Date.now() - 3 * 3600 * 1000);
      state.calendarYear = nowBrt.getUTCFullYear();
      state.calendarMonth = nowBrt.getUTCMonth();
      state.selectedCalendarDay = nowBrt.toISOString().slice(0, 10);
      loadAndRenderCalendar();
    };
    const nextBtn = document.createElement('button');
    nextBtn.className = 'btn btn-sm btn-secondary';
    nextBtn.textContent = 'Próximo →';
    nextBtn.onclick = () => {
      state.calendarMonth += 1;
      if (state.calendarMonth > 11) {
        state.calendarMonth = 0;
        state.calendarYear += 1;
      }
      loadAndRenderCalendar();
    };
    nav.append(prevBtn, todayBtn, nextBtn);
    header.append(hTitle, nav);
    els.calendarPanel.appendChild(header);

    // Group posts by BRT YYYY-MM-DD
    const byDay = {};
    for (const p of state.allPostsCache) {
      const refIso = p.status === 'published' ? (p.published_at_utc || p.due_at_utc) : (p.next_retry_at_utc || p.due_at_utc);
      const ymd = utcToBrtYmd(refIso);
      if (!ymd) continue;
      if (!byDay[ymd]) byDay[ymd] = [];
      byDay[ymd].push({ ...p, _hm: utcToBrtHm(refIso) });
    }

    const gridWrap = document.createElement('div');
    gridWrap.className = 'cal-grid-wrap';
    const wdRow = document.createElement('div');
    wdRow.className = 'cal-weekdays';
    for (const wd of weekdays) {
      const d = document.createElement('div');
      d.textContent = wd;
      wdRow.appendChild(d);
    }
    gridWrap.appendChild(wdRow);

    const grid = document.createElement('div');
    grid.className = 'cal-grid';

    const firstDay = new Date(Date.UTC(state.calendarYear, state.calendarMonth, 1));
    const startDow = firstDay.getUTCDay();
    const startCursor = new Date(firstDay.getTime() - startDow * 86400000);
    const todayBrtYmd = new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 10);

    for (let i = 0; i < 42; i++) {
      const cur = new Date(startCursor.getTime() + i * 86400000);
      const ymd = cur.toISOString().slice(0, 10);
      const inMonth = cur.getUTCMonth() === state.calendarMonth;
      const items = byDay[ymd] || [];

      const cell = document.createElement('div');
      cell.className = 'cal-cell';
      if (!inMonth) cell.classList.add('other-month');
      if (ymd === todayBrtYmd) cell.classList.add('today');
      if (ymd === state.selectedCalendarDay) cell.classList.add('selected');
      cell.onclick = () => {
        state.selectedCalendarDay = ymd;
        loadAndRenderCalendar();
      };

      const dHead = document.createElement('div');
      dHead.className = 'cal-day-head';
      const dNum = document.createElement('span');
      dNum.textContent = String(cur.getUTCDate());
      dHead.appendChild(dNum);
      if (items.length === 0 && ymd >= todayBrtYmd && inMonth) {
        const gap = document.createElement('span');
        gap.className = 'cal-gap-badge';
        gap.textContent = '+ livre';
        dHead.appendChild(gap);
      }
      cell.appendChild(dHead);

      for (const item of items.slice(0, 3)) {
        const plat = item.platform || 'threads';
        const chip = document.createElement('div');
        chip.className = `cal-chip plat-${plat}`;
        chip.textContent = `${PLATFORM_SHORT[plat] || plat} ${item._hm} · ${item.cut_id}`;
        chip.title = `${PLATFORM_NAMES[plat] || plat} · ${item.title} (${statusLabel(item.status, item)})`;
        cell.appendChild(chip);
      }
      if (items.length > 3) {
        const more = document.createElement('span');
        more.className = 'muted-sm';
        more.textContent = `+${items.length - 3} itens`;
        cell.appendChild(more);
      }

      grid.appendChild(cell);
    }

    gridWrap.appendChild(grid);
    els.calendarPanel.appendChild(gridWrap);

    // Selected Day Detail Drawer
    const detail = document.createElement('div');
    detail.className = 'cal-day-detail';
    const selItems = byDay[state.selectedCalendarDay] || [];

    const detHead = document.createElement('div');
    detHead.className = 'field-row';
    const [yy, mm, dd] = state.selectedCalendarDay.split('-');
    const detTitle = document.createElement('strong');
    detTitle.textContent = `Agenda de ${dd}/${mm}/${yy} · ${selItems.length} item(ns)`;
    const addOnDayBtn = document.createElement('button');
    addOnDayBtn.type = 'button';
    addOnDayBtn.className = 'btn btn-sm btn-primary';
    addOnDayBtn.textContent = '+ Agendar neste dia';
    addOnDayBtn.onclick = () => openPostModal(null, state.selectedCalendarDay);
    detHead.append(detTitle, addOnDayBtn);
    detail.appendChild(detHead);

    if (!selItems.length) {
      const p = document.createElement('p');
      p.className = 'muted-sm';
      p.textContent = 'Dia livre na fila! Clique em "+ Agendar neste dia" para preencher este espaço.';
      detail.appendChild(p);
    } else {
      const list = document.createElement('div');
      list.className = 'stack-sm';
      list.style.marginTop = '12px';
      for (const it of selItems) {
        const row = document.createElement('div');
        row.className = 'cleanup-row';
        const plat = it.platform || 'threads';
        const pill = document.createElement('span');
        pill.className = `plat-pill plat-${plat}`;
        pill.textContent = PLATFORM_NAMES[plat] || plat;
        const st = document.createElement('span');
        st.className = `status-pill st-${it.status}`;
        st.textContent = statusLabel(it.status, it);
        const info = document.createElement('span');
        info.style.flex = '1';
        info.textContent = `${it._hm} BRT · ${it.title} (${it.cut_id})`;
        row.append(pill, st, info);
        if (it.status === 'reminder_sent') {
          const cf = document.createElement('button');
          cf.type = 'button';
          cf.className = 'btn btn-sm btn-success';
          cf.textContent = 'Confirmar publicação';
          cf.onclick = () => openConfirmManualModal(it);
          row.appendChild(cf);
        }
        if (it.status !== 'published' && it.status !== 'publishing') {
          const ed = document.createElement('button');
          ed.className = 'btn btn-sm btn-secondary';
          ed.textContent = 'Editar';
          ed.onclick = () => openPostModal(it);
          row.appendChild(ed);
        }
        list.appendChild(row);
      }
      detail.appendChild(list);
    }
    els.calendarPanel.appendChild(detail);
  }

  // -------------------------------------------------------------------
  // Social Metrics & Comments Inbox
  // -------------------------------------------------------------------

  async function loadAndRenderSocial(forceRefresh = false) {
    hideAllMainPanels();
    els.socialPanel.classList.remove('hidden');
    if (forceRefresh || !state.socialData) {
      els.socialPanel.innerHTML = '<div class="empty-state">Carregando métricas e posts das redes Meta...</div>';
      try {
        state.socialData = await api(
          `/api/social/overview?platform=${encodeURIComponent(state.activePlatform)}&limit=12&refresh=${forceRefresh ? 'true' : 'false'}`
        );
      } catch (err) {
        els.socialPanel.innerHTML = `<div class="error-box">Erro ao carregar métricas: ${err.message}</div>`;
        return;
      }
    }

    const data = state.socialData;
    els.socialPanel.innerHTML = '';

    const bar = document.createElement('div');
    bar.className = 'social-toolbar';
    const metaNote = document.createElement('span');
    metaNote.className = 'muted-sm mono';
    metaNote.textContent = `Cache: ${data.cached ? 'em memória (5 min)' : 'atualizado agora'} · ${data.fetched_at_utc || ''}`;
    const refBtn = document.createElement('button');
    refBtn.type = 'button';
    refBtn.className = 'btn btn-sm btn-primary';
    refBtn.textContent = 'Atualizar da Meta';
    refBtn.onclick = () => {
      state.socialData = null;
      loadAndRenderSocial(true);
    };
    bar.append(metaNote, refBtn);
    els.socialPanel.appendChild(bar);

    const acc = data.accounts || {};
    const accGrid = document.createElement('div');
    accGrid.className = 'social-accounts-grid';

    const th = acc.threads || {};
    accGrid.appendChild(buildAccountCard('Threads', `@${th.username || 'bearpixelbr'}`, th.connected, [
      th.days_remaining != null ? `Token: ~${Math.round(th.days_remaining)} dias` : 'Token: --',
    ], 'plat-threads'));

    const ig = acc.instagram || {};
    accGrid.appendChild(buildAccountCard('Instagram', `@${ig.username || 'bearpixelbr'}`, ig.connected, [
      `Seguidores: ${ig.followers_count ?? '--'}`,
      `Mídias: ${ig.media_count ?? '--'}`,
    ], 'plat-instagram'));

    const fb = acc.facebook || {};
    accGrid.appendChild(buildAccountCard('Facebook Page', fb.name || 'Bear Pixel', fb.connected, [
      `Seguidores: ${fb.followers_count ?? '--'}`,
      `Curtidas Página: ${fb.fan_count ?? '--'}`,
    ], 'plat-facebook'));

    const tk = acc.tiktok || {};
    accGrid.appendChild(buildAccountCard('TikTok (Buffer)', `@${tk.username || 'bear.pixel'}`, tk.connected, [
      tk.connected ? 'Ponte: Buffer shareNow' : (tk.error || 'Desconectado'),
      'Métricas/comentários no app TikTok',
    ], 'plat-tiktok'));

    const kw = acc.kwai || {};
    accGrid.appendChild(buildAccountCard('Kwai (Manual)', `@${kw.username || 'bearpixelbr'}`, kw.connected !== false, [
      `Seguidores: ${kw.followers_count ?? 19} · Base manual: ${kw.manual_posts_baseline ?? 2}`,
      `Fila: ${kw.scheduled_count ?? 0} agend · ${kw.reminder_sent_count ?? 0} lembr · ${kw.published_count ?? 0} pub`,
      kw.whatsapp_ready ? 'Lembrete WhatsApp: ativo' : 'Entrega manual via WhatsApp',
    ], 'plat-kwai'));

    els.socialPanel.appendChild(accGrid);

    const feedGrid = document.createElement('div');
    feedGrid.className = 'social-feed-grid';
    const items = (data.items || []).filter(
      (it) => state.activePlatform === 'all' || it.platform === state.activePlatform
    );

    if (!items.length) {
      const emp = document.createElement('div');
      emp.className = 'empty-state';
      if (state.activePlatform === 'tiktok') {
        emp.textContent = 'Métricas e comentários do TikTok não são expostos pela ponte Buffer (use "Todas", Threads, Instagram ou Facebook).';
      } else if (state.activePlatform === 'kwai') {
        emp.textContent = 'Métricas e comentários do Kwai não possuem API oficial — acompanhe os resultados no app Kwai.';
      } else {
        emp.textContent = 'Nenhum post encontrado nas APIs da Meta para este filtro.';
      }
      feedGrid.appendChild(emp);
    }

    for (const it of items) {
      const card = document.createElement('article');
      card.className = 'post-card';

      const head = document.createElement('div');
      head.className = 'post-head';
      const pp = document.createElement('span');
      pp.className = `plat-pill plat-${it.platform}`;
      pp.textContent = PLATFORM_NAMES[it.platform] || it.platform;
      const dt = document.createElement('span');
      dt.className = 'post-date';
      dt.textContent = it.timestamp_brt || it.timestamp || '--';
      head.append(pp, dt);
      card.appendChild(head);

      const cap = document.createElement('pre');
      cap.className = 'post-caption';
      cap.textContent = it.caption || '(sem legenda)';
      card.appendChild(cap);

      const m = it.metrics || {};
      const mRow = document.createElement('div');
      mRow.className = 'metric-badges';
      const metricList = [
        ['Views', m.views],
        ['Alcance', m.reach],
        ['Curtidas', m.likes],
        ['Comentários', m.comments],
        ['Shares', m.shares],
        ['Salvos', m.saved],
      ];
      for (const [label, val] of metricList) {
        if (val === null || val === undefined) continue;
        const b = document.createElement('span');
        b.className = 'metric-badge';
        b.textContent = `${label}: ${val}`;
        mRow.appendChild(b);
      }
      card.appendChild(mRow);

      const commentsWrap = document.createElement('div');
      commentsWrap.className = 'comments-drawer hidden';

      const acts = document.createElement('div');
      acts.className = 'post-actions';
      if (it.permalink) {
        const a = document.createElement('a');
        a.href = it.permalink;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        a.className = 'btn btn-sm btn-success';
        a.textContent = 'Abrir post';
        acts.appendChild(a);
      }
      const cBtn = document.createElement('button');
      cBtn.type = 'button';
      cBtn.className = 'btn btn-sm btn-secondary';
      cBtn.textContent = 'Ver Comentários';
      cBtn.onclick = async () => {
        if (!commentsWrap.classList.contains('hidden')) {
          commentsWrap.classList.add('hidden');
          cBtn.textContent = 'Ver Comentários';
          return;
        }
        await loadCommentsInto(it.platform, it.id, commentsWrap, cBtn);
      };
      acts.appendChild(cBtn);

      card.append(acts, commentsWrap);
      feedGrid.appendChild(card);
    }
    els.socialPanel.appendChild(feedGrid);
  }

  function buildAccountCard(title, subtitle, connected, lines, pillClass) {
    const card = document.createElement('div');
    card.className = 'account-card';
    const top = document.createElement('div');
    top.className = 'field-row';
    const badge = document.createElement('span');
    badge.className = `plat-pill ${pillClass}`;
    badge.textContent = title;
    const st = document.createElement('span');
    st.className = `status-pill ${connected ? 'st-published' : 'st-failed'}`;
    st.textContent = connected ? 'Conectado' : 'Erro';
    top.append(badge, st);

    const sub = document.createElement('strong');
    sub.textContent = subtitle;
    card.append(top, sub);

    for (const l of lines) {
      const p = document.createElement('span');
      p.className = 'muted-sm mono';
      p.textContent = l;
      card.appendChild(p);
    }
    return card;
  }

  async function loadCommentsInto(platform, postId, container, toggleBtn) {
    container.classList.remove('hidden');
    container.innerHTML = '<span class="muted-sm">Buscando comentários...</span>';
    toggleBtn.textContent = 'Ocultar Comentários';
    try {
      const res = await api(
        `/api/social/comments?platform=${encodeURIComponent(platform)}&post_id=${encodeURIComponent(postId)}`
      );
      const comments = res.comments || [];
      container.innerHTML = '';

      if (!comments.length) {
        const empty = document.createElement('span');
        empty.className = 'muted-sm';
        empty.textContent = 'Nenhum comentário ainda neste post.';
        container.appendChild(empty);
      }

      for (const c of comments) {
        const item = document.createElement('div');
        item.className = 'comment-item';
        const author = document.createElement('strong');
        author.textContent = `@${c.author}: `;
        const txt = document.createElement('span');
        txt.textContent = c.text;
        item.append(author, txt);

        for (const rep of c.replies || []) {
          const rDiv = document.createElement('div');
          rDiv.className = 'comment-nested';
          rDiv.textContent = `@${rep.author}: ${rep.text}`;
          item.appendChild(rDiv);
        }

        const rForm = document.createElement('form');
        rForm.className = 'reply-form';
        const rIn = document.createElement('input');
        rIn.type = 'text';
        rIn.placeholder = `Responder @${c.author}...`;
        rIn.required = true;
        const rBtn = document.createElement('button');
        rBtn.type = 'submit';
        rBtn.className = 'btn btn-sm btn-primary';
        rBtn.textContent = 'Responder';
        rForm.onsubmit = async (ev) => {
          ev.preventDefault();
          const message = rIn.value.trim();
          if (!message) return;
          rBtn.disabled = true;
          try {
            await api('/api/social/comments/reply', {
              method: 'POST',
              body: JSON.stringify({ platform, comment_id: c.id, message }),
            });
            toast('Resposta publicada!');
            await loadCommentsInto(platform, postId, container, toggleBtn);
          } catch (e) {
            toast(e.message, 'err');
            rBtn.disabled = false;
          }
        };
        rForm.append(rIn, rBtn);
        item.appendChild(rForm);
        container.appendChild(item);
      }
    } catch (err) {
      container.innerHTML = `<span class="form-error">Erro: ${err.message}</span>`;
    }
  }

  // -------------------------------------------------------------------
  // Logs View
  // -------------------------------------------------------------------

  async function loadAndRenderLogs() {
    hideAllMainPanels();
    els.logsPanel.classList.remove('hidden');
    els.logsPanel.innerHTML = '';

    const res = await api('/api/logs?limit=100');
    const logs = res.logs || [];
    if (!logs.length) {
      const empty = document.createElement('div');
      empty.className = 'empty-state';
      empty.textContent = 'Nenhum evento registrado ainda.';
      els.logsPanel.appendChild(empty);
      return;
    }

    for (const lg of logs) {
      const row = document.createElement('div');
      row.className = 'log-row';
      const ts = document.createElement('span');
      ts.className = 'mono muted-sm';
      ts.textContent = lg.created_at_brt || lg.created_at_utc;
      const lvl = document.createElement('span');
      lvl.className = `mono lvl-${lg.level}`;
      lvl.textContent = lg.level;
      const ev = document.createElement('span');
      ev.className = 'mono';
      ev.textContent = lg.event;
      const cid = document.createElement('span');
      cid.className = 'mono muted-sm';
      cid.textContent = lg.cut_id || '-';
      const msg = document.createElement('span');
      msg.textContent = lg.message;
      row.append(ts, lvl, ev, cid, msg);
      els.logsPanel.appendChild(row);
    }
  }

  // -------------------------------------------------------------------
  // Config View (WhatsApp Alerts + Password Rotation + Cloudinary Cleanup)
  // -------------------------------------------------------------------

  async function loadAndRenderConfig() {
    hideAllMainPanels();
    els.configPanel.classList.remove('hidden');
    els.configPanel.innerHTML = '<div class="empty-state">Carregando configurações...</div>';

    try {
      const [settingsRes, candRes] = await Promise.all([
        api('/api/settings'),
        api('/api/maintenance/cloudinary-candidates?min_age_days=30'),
      ]);
      state.settingsData = settingsRes;
      state.cleanupCandidates = candRes;
    } catch (err) {
      els.configPanel.innerHTML = `<div class="error-box">Erro ao carregar configurações: ${err.message}</div>`;
      return;
    }

    const wa = state.settingsData.whatsapp || {};
    const cld = state.cleanupCandidates || {};
    els.configPanel.innerHTML = '';

    // Reminder banner for TikTok bridge + Meta separation
    const banner = document.createElement('div');
    banner.className = 'config-banner';
    banner.innerHTML = '<strong>Arquitetura unificada:</strong> <strong>Threads</strong>, <strong>Instagram</strong> e <strong>Facebook</strong> publicam direto pela Meta API. O <strong>TikTok</strong> agora também entra na fila do Publica (sem limite de 10 posts) e é despachado no horário exato pela ponte Buffer <code>shareNow</code> com conta pública.';
    els.configPanel.appendChild(banner);

    // Card 1: WhatsApp Evolution Alerts
    const waCard = document.createElement('section');
    waCard.className = 'config-card';
    const waHead = document.createElement('div');
    waHead.className = 'field-row';
    const waTitle = document.createElement('h3');
    waTitle.textContent = 'Alertas WhatsApp (Evolution API)';
    const waPill = document.createElement('span');
    const waState = wa.connection_state || 'not_configured';
    waPill.className = `status-pill ${waState === 'open' ? 'st-published' : 'st-failed'}`;
    waPill.textContent = waState;
    waHead.append(waTitle, waPill);
    waCard.appendChild(waHead);

    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch]));

    const waForm = document.createElement('form');
    waForm.className = 'stack-sm';
    waForm.innerHTML = `
      <label class="inline-check">
        <input type="checkbox" id="cfg-wa-enabled" ${wa.whatsapp_enabled ? 'checked' : ''} />
        <span>Ativar notificações automáticas no WhatsApp</span>
      </label>
      <div class="grid-2">
        <label class="field">
          <span>Instância Evolution</span>
          <input type="text" id="cfg-wa-inst" value="${esc(wa.whatsapp_instance || 'default')}" />
        </label>
        <label class="field">
          <span>Número destino (DDI+DDD+Num)</span>
          <input type="text" id="cfg-wa-num" value="${esc(wa.whatsapp_number || '')}" placeholder="5511999999999" />
        </label>
      </div>
      <label class="inline-check">
        <input type="checkbox" id="cfg-wa-ok" ${wa.notify_on_success ? 'checked' : ''} />
        <span>Avisar quando post for publicado com link</span>
      </label>
      <label class="inline-check">
        <input type="checkbox" id="cfg-wa-fail" ${wa.notify_on_failure ? 'checked' : ''} />
        <span>Avisar em falhas definitivas de publicação</span>
      </label>
      <label class="inline-check">
        <input type="checkbox" id="cfg-wa-tok" ${wa.notify_on_token ? 'checked' : ''} />
        <span>Avisar renovação ou erro de token Meta</span>
      </label>
      <div class="post-actions">
        <button type="submit" class="btn btn-primary btn-sm">Salvar Alertas</button>
        <button type="button" id="cfg-wa-test-btn" class="btn btn-secondary btn-sm">Enviar Teste</button>
      </div>
    `;
    waForm.onsubmit = async (ev) => {
      ev.preventDefault();
      try {
        await api('/api/settings', {
          method: 'PATCH',
          body: JSON.stringify({
            whatsapp_enabled: document.getElementById('cfg-wa-enabled').checked,
            whatsapp_instance: document.getElementById('cfg-wa-inst').value.trim(),
            whatsapp_number: document.getElementById('cfg-wa-num').value.trim(),
            notify_on_success: document.getElementById('cfg-wa-ok').checked,
            notify_on_failure: document.getElementById('cfg-wa-fail').checked,
            notify_on_token: document.getElementById('cfg-wa-tok').checked,
          }),
        });
        toast('Configurações de WhatsApp salvas!');
        await loadAndRenderConfig();
      } catch (e) {
        toast(e.message, 'err');
      }
    };
    waCard.appendChild(waForm);
    els.configPanel.appendChild(waCard);

    document.getElementById('cfg-wa-test-btn').onclick = async () => {
      try {
        const res = await api('/api/settings/whatsapp-test', { method: 'POST' });
        toast(`Teste enviado para ${res.number} via "${res.instance}"!`);
      } catch (e) {
        toast(e.message, 'err');
      }
    };

    // Card 2: Password Rotation
    const pwCard = document.createElement('section');
    pwCard.className = 'config-card';
    const pwTitle = document.createElement('h3');
    pwTitle.textContent = 'Segurança · Alterar Senha';
    const pwForm = document.createElement('form');
    pwForm.className = 'stack-sm';
    pwForm.innerHTML = `
      <label class="field">
        <span>Senha atual</span>
        <input type="password" id="cfg-pw-cur" autocomplete="current-password" required />
      </label>
      <label class="field">
        <span>Nova senha (mín. 8 caracteres)</span>
        <input type="password" id="cfg-pw-new" minlength="8" autocomplete="new-password" required />
      </label>
      <label class="field">
        <span>Confirmar nova senha</span>
        <input type="password" id="cfg-pw-conf" minlength="8" autocomplete="new-password" required />
      </label>
      <div class="post-actions">
        <button type="submit" class="btn btn-primary btn-sm">Alterar Senha</button>
      </div>
    `;
    pwForm.onsubmit = async (ev) => {
      ev.preventDefault();
      const cur = document.getElementById('cfg-pw-cur').value;
      const nw = document.getElementById('cfg-pw-new').value;
      const cf = document.getElementById('cfg-pw-conf').value;
      if (nw !== cf) {
        toast('A confirmação da nova senha não confere.', 'err');
        return;
      }
      try {
        await api('/api/settings/password', {
          method: 'POST',
          body: JSON.stringify({ current_password: cur, new_password: nw }),
        });
        toast('Senha atualizada com sucesso!');
        pwForm.reset();
      } catch (e) {
        toast(e.message, 'err');
      }
    };
    pwCard.append(pwTitle, pwForm);
    els.configPanel.appendChild(pwCard);

    // Card 3: Cloudinary Cleanup
    const cldCard = document.createElement('section');
    cldCard.className = 'config-card';
    cldCard.style.gridColumn = '1 / -1';
    const cldTitle = document.createElement('h3');
    cldTitle.textContent = 'Manutenção Cloudinary (Mídias Antigas)';
    cldCard.appendChild(cldTitle);

    if (!cld.destroy_enabled) {
      const warn = document.createElement('p');
      warn.className = 'muted-sm';
      warn.textContent = 'Modo consulta: adicione CLOUDINARY_API_KEY e CLOUDINARY_API_SECRET no .env da VPS para habilitar exclusão direta via painel.';
      cldCard.appendChild(warn);
    }

    const ctrlRow = document.createElement('div');
    ctrlRow.className = 'post-actions';
    const daysInput = document.createElement('input');
    daysInput.type = 'number';
    daysInput.min = '0';
    daysInput.value = String(cld.min_age_days ?? 30);
    daysInput.style.maxWidth = '110px';
    const scanBtn = document.createElement('button');
    scanBtn.type = 'button';
    scanBtn.className = 'btn btn-secondary btn-sm';
    scanBtn.textContent = 'Buscar candidatos';
    const cleanList = document.createElement('div');
    cleanList.className = 'cleanup-list';

    function renderCandidates(listData) {
      cleanList.innerHTML = '';
      const cands = listData.candidates || [];
      if (!cands.length) {
        const em = document.createElement('p');
        em.className = 'muted-sm';
        em.textContent = `Nenhuma mídia elegível (todas as redes publicadas há >= ${listData.min_age_days} dias).`;
        cleanList.appendChild(em);
        return;
      }
      for (const c of cands) {
        const r = document.createElement('label');
        r.className = 'cleanup-row';
        const cb = document.createElement('input');
        cb.type = 'checkbox';
        cb.className = 'cleanup-cb';
        cb.value = c.url;
        cb.checked = true;
        const txt = document.createElement('div');
        const strong = document.createElement('strong');
        strong.textContent = c.cut_ids.join(', ');
        const metaSpan = document.createElement('span');
        metaSpan.className = 'muted-sm';
        metaSpan.textContent = ` (${c.platforms.join(', ')}) · último envio: ${c.last_published_at_brt || c.last_published_at_utc}`;
        const urlSpan = document.createElement('span');
        urlSpan.className = 'muted-sm mono';
        urlSpan.style.display = 'block';
        urlSpan.textContent = c.url;
        txt.append(strong, metaSpan, urlSpan);
        r.append(cb, txt);
        cleanList.appendChild(r);
      }
    }

    renderCandidates(cld);
    scanBtn.onclick = async () => {
      try {
        const res = await api(`/api/maintenance/cloudinary-candidates?min_age_days=${encodeURIComponent(daysInput.value || 30)}`);
        renderCandidates(res);
      } catch (e) {
        toast(e.message, 'err');
      }
    };

    const execBtn = document.createElement('button');
    execBtn.type = 'button';
    execBtn.className = 'btn btn-danger btn-sm';
    execBtn.disabled = !cld.destroy_enabled;
    execBtn.textContent = 'Limpar selecionados no Cloudinary';
    execBtn.onclick = () => {
      const selectedUrls = Array.from(cleanList.querySelectorAll('.cleanup-cb:checked')).map((c) => c.value);
      if (!selectedUrls.length) {
        toast('Selecione ao menos 1 mídia.', 'err');
        return;
      }
      confirmAction(
        'Apagar mídias do Cloudinary?',
        `Remover permanentemente ${selectedUrls.length} arquivo(s) do Cloudinary já publicados em todas as redes?`,
        async () => {
          const res = await api('/api/maintenance/cloudinary-cleanup', {
            method: 'POST',
            body: JSON.stringify({ min_age_days: Number(daysInput.value || 30), urls: selectedUrls }),
          });
          toast(`${(res.deleted || []).length} asset(s) processado(s)!`);
          await loadAndRenderConfig();
        }
      );
    };

    const lblDays = document.createElement('span');
    lblDays.className = 'muted-sm';
    lblDays.textContent = 'Idade mínima (dias):';
    ctrlRow.append(lblDays, daysInput, scanBtn, execBtn);
    cldCard.append(ctrlRow, cleanList);
    els.configPanel.appendChild(cldCard);
  }

  // -------------------------------------------------------------------
  // Modal: Multi-Platform Create & Single-Platform Edit
  // -------------------------------------------------------------------

  function getSelectedMultiPlatforms() {
    return Array.from(document.querySelectorAll('.multi-plat-cb:checked')).map((cb) => cb.value);
  }

  function renderMultiTargets(defaultDateYmd = null, preserveInputs = true) {
    const existingValues = {};
    if (preserveInputs) {
      els.multiTargetsContainer.querySelectorAll('.target-box').forEach((box) => {
        const p = box.dataset.platform;
        existingValues[p] = {
          due: box.querySelector('.target-due')?.value || '',
          cap: box.querySelector('.target-cap')?.value || '',
        };
      });
    }

    const selected = getSelectedMultiPlatforms();
    els.multiTargetsContainer.innerHTML = '';
    if (!selected.length) {
      els.multiTargetsContainer.innerHTML = '<p class="form-error">Selecione ao menos 1 rede de destino.</p>';
      return;
    }

    selected.forEach((plat, idx) => {
      const box = document.createElement('div');
      box.className = 'target-box';
      box.dataset.platform = plat;

      const limit = PLATFORM_CAP_LIMIT[plat] || 5000;
      const head = document.createElement('div');
      head.className = 'field-row';
      const badge = document.createElement('span');
      badge.className = `plat-pill plat-${plat}`;
      badge.textContent = PLATFORM_NAMES[plat] || plat;
      const counter = document.createElement('span');
      counter.className = 'mono muted-sm';

      const dueInput = document.createElement('input');
      dueInput.type = 'datetime-local';
      dueInput.className = 'target-due';
      dueInput.required = true;
      dueInput.value = existingValues[plat]?.due || formatUtcToBrtInputValue(null, defaultDateYmd, idx * 2);

      const capInput = document.createElement('textarea');
      capInput.className = 'target-cap';
      capInput.rows = plat === 'threads' ? 4 : 3;
      capInput.maxLength = limit;
      capInput.required = true;
      capInput.placeholder = `Legenda para ${PLATFORM_NAMES[plat]}...`;
      capInput.value = existingValues[plat]?.cap || '';

      function syncCount() {
        const len = capInput.value.length;
        counter.textContent = `${len} / ${limit} chars`;
        counter.style.color = (plat === 'threads' && len > 500) ? 'var(--red)' : 'var(--muted)';
      }
      capInput.oninput = syncCount;
      syncCount();

      head.append(badge, counter);
      const dueWrap = document.createElement('label');
      dueWrap.className = 'field';
      const dueLbl = document.createElement('span');
      dueLbl.textContent = `Horário ${PLATFORM_NAMES[plat]} (BRT)`;
      dueWrap.append(dueLbl, dueInput);

      box.append(head, dueWrap, capInput);
      if (plat === 'kwai') {
        const manNote = document.createElement('span');
        manNote.className = 'muted-sm';
        manNote.textContent = 'Entrega manual: no horário, você recebe vídeo + legenda + passo a passo no WhatsApp.';
        box.appendChild(manNote);
      }
      els.multiTargetsContainer.appendChild(box);
    });
  }

  function adaptCtasAcrossPlatforms() {
    const boxes = Array.from(els.multiTargetsContainer.querySelectorAll('.target-box'));
    if (!boxes.length) return;
    let baseText = '';
    for (const b of boxes) {
      const val = b.querySelector('.target-cap')?.value.trim();
      if (val) {
        baseText = val;
        break;
      }
    }
    if (!baseText) {
      toast('Escreva primeiro o texto base em uma das caixas antes de adaptar.', 'err');
      return;
    }

    // Strip existing CTA line if already formatted
    const cleaned = baseText
      .replace(/🎬\s*Documentário completo no YouTube[^\n]*/gi, '')
      .replace(/\n{3,}/g, '\n\n')
      .trim();

    for (const b of boxes) {
      const plat = b.dataset.platform;
      const ta = b.querySelector('.target-cap');
      let cta = '🎬 Documentário completo no YouTube (@bearpixelbr — link na bio)';
      if (plat === 'facebook') {
        cta = '🎬 Documentário completo no YouTube (@bearpixelbr — botão "Assistir agora" na página)';
      } else if (plat === 'tiktok') {
        cta = '🎬 Vídeo completo no YouTube (@bearpixelbr — link na bio)';
      } else if (plat === 'kwai') {
        cta = '🎬 Documentário completo no YouTube (@bearpixelbr)';
      }
      let combined = cleaned.includes('Documentário completo') || cleaned.includes('Vídeo completo no YouTube')
        ? cleaned
        : `${cleaned}\n\n${cta}`;
      if (plat === 'threads' && combined.length > 500) {
        const room = Math.max(40, 500 - cta.length - 5);
        combined = `${cleaned.slice(0, room).trim()}...\n\n${cta}`.slice(0, 500);
      }
      ta.value = combined;
      ta.dispatchEvent(new Event('input'));
    }
    toast('Legendas adaptadas por rede!');
  }

  function renderCarouselSlidesList() {
    const urls = state.carouselUrls || [];
    els.carouselCountBadge.textContent = `${urls.length} slide${urls.length === 1 ? '' : 's'}`;
    els.carouselCountBadge.style.color = urls.length >= 2 ? 'var(--cyan)' : 'var(--muted)';
    els.carouselSlidesList.innerHTML = '';
    if (!urls.length) {
      const empty = document.createElement('p');
      empty.className = 'muted-sm';
      empty.textContent = 'Nenhum slide adicionado. Cole URLs HTTPS ou envie imagens para o Cloudinary.';
      els.carouselSlidesList.appendChild(empty);
      return;
    }

    urls.forEach((url, idx) => {
      const row = document.createElement('div');
      row.className = 'carousel-slide-row';

      const idxSpan = document.createElement('span');
      idxSpan.className = 'mono muted-sm';
      idxSpan.textContent = `#${idx + 1}`;

      const thumb = document.createElement('img');
      thumb.className = 'carousel-slide-thumb';
      thumb.src = url;
      thumb.alt = `Slide ${idx + 1}`;

      const urlSpan = document.createElement('span');
      urlSpan.className = 'carousel-slide-url';
      urlSpan.title = url;
      urlSpan.textContent = url;

      const acts = document.createElement('div');
      acts.className = 'carousel-slide-actions';

      const upBtn = document.createElement('button');
      upBtn.type = 'button';
      upBtn.className = 'btn btn-sm btn-ghost';
      upBtn.textContent = '↑';
      upBtn.title = 'Mover para cima';
      upBtn.disabled = idx === 0;
      upBtn.onclick = () => {
        if (idx === 0) return;
        const copy = [...state.carouselUrls];
        [copy[idx - 1], copy[idx]] = [copy[idx], copy[idx - 1]];
        state.carouselUrls = copy;
        renderCarouselSlidesList();
      };

      const downBtn = document.createElement('button');
      downBtn.type = 'button';
      downBtn.className = 'btn btn-sm btn-ghost';
      downBtn.textContent = '↓';
      downBtn.title = 'Mover para baixo';
      downBtn.disabled = idx === urls.length - 1;
      downBtn.onclick = () => {
        if (idx >= urls.length - 1) return;
        const copy = [...state.carouselUrls];
        [copy[idx + 1], copy[idx]] = [copy[idx], copy[idx + 1]];
        state.carouselUrls = copy;
        renderCarouselSlidesList();
      };

      const rmBtn = document.createElement('button');
      rmBtn.type = 'button';
      rmBtn.className = 'btn btn-sm btn-danger';
      rmBtn.textContent = '×';
      rmBtn.title = 'Remover slide';
      rmBtn.onclick = () => {
        state.carouselUrls = state.carouselUrls.filter((_, i) => i !== idx);
        renderCarouselSlidesList();
      };

      acts.append(upBtn, downBtn, rmBtn);
      row.append(idxSpan, thumb, urlSpan, acts);
      els.carouselSlidesList.appendChild(row);
    });
  }

  function addCarouselUrlFromInput() {
    const val = (els.carouselUrlInput.value || '').trim();
    if (!val) return;
    if (!val.startsWith('https://')) {
      toast('A URL da imagem precisa começar com https://', 'err');
      return;
    }
    if (state.carouselUrls.length >= 20) {
      toast('Limite máximo de 20 slides atingido.', 'err');
      return;
    }
    state.carouselUrls.push(val);
    els.carouselUrlInput.value = '';
    renderCarouselSlidesList();
  }

  function syncMediaFields() {
    const t = els.formMediaType.value;
    els.videoUrlField.classList.toggle('hidden', t !== 'VIDEO');
    els.coverUrlField.classList.toggle('hidden', t !== 'VIDEO');
    els.igFeedToggleWrap.classList.toggle('hidden', t !== 'VIDEO');
    els.imageUrlField.classList.toggle('hidden', t !== 'IMAGE');
    els.carouselUrlsField.classList.toggle('hidden', t !== 'CAROUSEL');

    if (!els.formPostId.value) {
      const kwCb = document.querySelector('.multi-plat-cb[value="kwai"]');
      if (kwCb) {
        const allowKwai = t === 'VIDEO';
        kwCb.disabled = !allowKwai;
        if (!allowKwai && kwCb.checked) {
          kwCb.checked = false;
          renderMultiTargets(null, true);
        }
      }
    }
  }

  function updateSingleCaptionCounter() {
    const plat = els.formEditPlatform.value || 'threads';
    const limit = PLATFORM_CAP_LIMIT[plat] || 5000;
    const len = els.formCaption.value.length;
    els.captionCounter.textContent = `${len} / ${limit} chars`;
    els.captionCounter.style.color = (plat === 'threads' && len > 500) ? 'var(--red)' : 'var(--muted)';
  }

  function openPostModal(post = null, defaultDateYmd = null) {
    els.modalError.classList.add('hidden');
    els.uploadProgressWrap.classList.add('hidden');
    Array.from(els.formMediaType.options).forEach((opt) => {
      opt.disabled = false;
    });

    if (post) {
      const plat = post.platform || 'threads';
      if (plat === 'kwai') {
        Array.from(els.formMediaType.options).forEach((opt) => {
          opt.disabled = opt.value !== 'VIDEO';
        });
      }
      els.modalTitle.textContent = `Editar · ${post.cut_id}`;
      els.formPostId.value = String(post.id);
      els.formEditPlatform.value = plat;
      els.editPlatformBadge.textContent = PLATFORM_NAMES[plat] || plat;
      els.editPlatformBadge.className = `plat-pill plat-${plat}`;
      els.multiPlatformsWrap.classList.add('hidden');
      els.editPlatformRow.classList.remove('hidden');
      els.singleDueWrap.classList.remove('hidden');
      els.singleCaptionWrap.classList.remove('hidden');
      els.multiTargetsContainer.classList.add('hidden');

      els.formTitle.value = post.title || '';
      els.formCutId.value = post.cut_id || '';
      els.formCutId.disabled = true;
      els.formMediaType.value = post.media_type || 'VIDEO';
      els.formDueBrt.value = formatUtcToBrtInputValue(post.due_at_utc);
      els.formVideoUrl.value = post.video_url || '';
      els.formCoverUrl.value = post.cover_url || '';
      els.formImageUrl.value = post.image_url || '';
      state.carouselUrls = Array.isArray(post.image_urls) ? [...post.image_urls] : [];
      els.carouselUrlInput.value = '';
      renderCarouselSlidesList();
      els.formShareToFeed.checked = post.share_to_feed !== false;
      els.formCaption.value = post.caption || '';
      updateSingleCaptionCounter();
    } else {
      els.modalTitle.textContent = 'Novo Agendamento Multi-Rede';
      els.formPostId.value = '';
      els.formEditPlatform.value = '';
      els.multiPlatformsWrap.classList.remove('hidden');
      els.editPlatformRow.classList.add('hidden');
      els.singleDueWrap.classList.add('hidden');
      els.singleCaptionWrap.classList.add('hidden');
      els.multiTargetsContainer.classList.remove('hidden');

      document.querySelectorAll('.multi-plat-cb').forEach((cb) => {
        cb.disabled = false;
        cb.checked = true;
      });

      els.formTitle.value = '';
      els.formCutId.value = '';
      els.formCutId.disabled = false;
      els.formMediaType.value = 'VIDEO';
      els.formVideoUrl.value = '';
      els.formCoverUrl.value = '';
      els.formImageUrl.value = '';
      state.carouselUrls = [];
      els.carouselUrlInput.value = '';
      renderCarouselSlidesList();
      els.formShareToFeed.checked = true;
      els.multiTargetsContainer.innerHTML = '';
      renderMultiTargets(defaultDateYmd, false);
    }

    syncMediaFields();
    els.postModal.classList.remove('hidden');
  }

  function closePostModal() {
    els.postModal.classList.add('hidden');
  }

  function confirmAction(title, body, onOk, options = null) {
    els.confirmTitle.textContent = title;
    els.confirmBody.textContent = body;
    if (options && options.inputLabel && els.confirmInputWrap) {
      els.confirmInputLabel.textContent = options.inputLabel;
      els.confirmInput.placeholder = options.inputPlaceholder || 'https://...';
      els.confirmInput.value = options.initialValue || '';
      els.confirmInputWrap.classList.remove('hidden');
    } else if (els.confirmInputWrap) {
      els.confirmInput.value = '';
      els.confirmInputWrap.classList.add('hidden');
    }
    state.confirmCallback = onOk;
    els.confirmModal.classList.remove('hidden');
  }

  function closeConfirmModal() {
    els.confirmModal.classList.add('hidden');
    if (els.confirmInputWrap) {
      els.confirmInput.value = '';
      els.confirmInputWrap.classList.add('hidden');
    }
    state.confirmCallback = null;
  }

  function uploadFileToCloudinary(file, resourceType, onProgress) {
    return new Promise((resolve, reject) => {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('upload_preset', state.cloudinary.upload_preset);
      const endpoint = `https://api.cloudinary.com/v1_1/${encodeURIComponent(state.cloudinary.cloud_name)}/${resourceType}/upload`;

      const xhr = new XMLHttpRequest();
      xhr.open('POST', endpoint, true);
      xhr.upload.onprogress = (evt) => {
        if (evt.lengthComputable && onProgress) {
          onProgress(evt.loaded / evt.total);
        }
      };
      xhr.onload = () => {
        try {
          const data = JSON.parse(xhr.responseText);
          if (xhr.status >= 200 && xhr.status < 300 && data.secure_url) {
            resolve(data.secure_url);
          } else {
            reject(new Error(data.error?.message || 'Erro no upload Cloudinary.'));
          }
        } catch {
          reject(new Error('Resposta inválida do Cloudinary.'));
        }
      };
      xhr.onerror = () => reject(new Error('Falha de rede ao enviar arquivo ao Cloudinary.'));
      xhr.send(fd);
    });
  }

  function bindCloudinaryUpload(inputEl, resourceType, targetUrlInput, okToast) {
    inputEl.onchange = async () => {
      const file = inputEl.files[0];
      if (!file || !state.cloudinary.enabled) return;
      els.uploadProgressWrap.classList.remove('hidden');
      els.uploadProgressBar.style.width = '5%';
      try {
        const secureUrl = await uploadFileToCloudinary(file, resourceType, (ratio) => {
          els.uploadProgressBar.style.width = `${Math.round(ratio * 100)}%`;
        });
        targetUrlInput.value = secureUrl;
        toast(okToast);
      } catch (err) {
        toast(err.message, 'err');
      } finally {
        inputEl.value = '';
      }
    };
  }

  // Event bindings
  els.togglePwBtn.onclick = () => {
    const isPw = els.loginPassword.type === 'password';
    els.loginPassword.type = isPw ? 'text' : 'password';
    els.togglePwBtn.textContent = isPw ? 'Ocultar' : 'Ver';
  };

  els.loginForm.onsubmit = async (e) => {
    e.preventDefault();
    els.loginError.classList.add('hidden');
    els.loginSubmit.disabled = true;
    try {
      await api('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ password: els.loginPassword.value }),
      });
      els.loginPassword.value = '';
      showApp();
      await refreshAll();
    } catch (err) {
      els.loginError.textContent = err.message;
      els.loginError.classList.remove('hidden');
    } finally {
      els.loginSubmit.disabled = false;
    }
  };

  els.logoutBtn.onclick = async () => {
    await api('/api/auth/logout', { method: 'POST' }).catch(() => {});
    showLogin();
  };

  els.refreshTokenBtn.onclick = () => confirmAction(
    'Renovar token do Threads?',
    'Estende a validade do token de longo prazo por mais 60 dias na Meta.',
    async () => {
      try {
        const res = await api('/api/token/refresh', { method: 'POST' });
        toast(`Token renovado! Validade de ~${Math.round(res.days_remaining)} dias.`);
        await refreshAll();
      } catch (e) {
        toast(e.message, 'err');
      }
    }
  );

  els.newPostBtn.onclick = () => openPostModal(null);
  els.modalCloseBtn.onclick = closePostModal;
  els.modalCancelBtn.onclick = closePostModal;
  els.confirmCancelBtn.onclick = closeConfirmModal;
  els.confirmOkBtn.onclick = async () => {
    const cb = state.confirmCallback;
    const inputVal = els.confirmInput && !els.confirmInputWrap?.classList.contains('hidden')
      ? els.confirmInput.value.trim()
      : '';
    closeConfirmModal();
    if (cb) await cb(inputVal);
  };

  els.formMediaType.onchange = syncMediaFields;
  els.formCaption.oninput = updateSingleCaptionCounter;
  els.adaptCtaBtn.onclick = adaptCtasAcrossPlatforms;
  els.carouselAddUrlBtn.onclick = addCarouselUrlFromInput;
  els.carouselUrlInput.onkeydown = (ev) => {
    if (ev.key === 'Enter') {
      ev.preventDefault();
      addCarouselUrlFromInput();
    }
  };
  document.querySelectorAll('.multi-plat-cb').forEach((cb) => {
    cb.onchange = () => renderMultiTargets(null, true);
  });

  bindCloudinaryUpload(els.cloudinaryFileInput, 'video', els.formVideoUrl, 'Vídeo enviado ao Cloudinary!');
  bindCloudinaryUpload(els.cloudinaryCoverInput, 'image', els.formCoverUrl, 'Capa enviada ao Cloudinary!');
  bindCloudinaryUpload(els.cloudinaryImageInput, 'image', els.formImageUrl, 'Imagem enviada ao Cloudinary!');

  els.cloudinaryCarouselInput.onchange = async () => {
    const files = Array.from(els.cloudinaryCarouselInput.files || []);
    if (!files.length || !state.cloudinary.enabled) return;
    const room = Math.max(0, 20 - state.carouselUrls.length);
    const toUpload = files.slice(0, room);
    if (!toUpload.length) {
      toast('Limite máximo de 20 slides atingido.', 'err');
      els.cloudinaryCarouselInput.value = '';
      return;
    }
    els.uploadProgressWrap.classList.remove('hidden');
    let uploaded = 0;
    try {
      for (let i = 0; i < toUpload.length; i++) {
        const f = toUpload[i];
        const url = await uploadFileToCloudinary(f, 'image', (ratio) => {
          const overall = ((i + ratio) / toUpload.length) * 100;
          els.uploadProgressBar.style.width = `${Math.round(overall)}%`;
        });
        state.carouselUrls.push(url);
        renderCarouselSlidesList();
        uploaded += 1;
      }
      toast(`${uploaded} slide(s) enviado(s) ao Cloudinary!`);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      els.cloudinaryCarouselInput.value = '';
    }
  };

  els.postForm.onsubmit = async (e) => {
    e.preventDefault();
    els.modalError.classList.add('hidden');
    els.modalSaveBtn.disabled = true;

    const editId = els.formPostId.value;
    const mtype = els.formMediaType.value;

    try {
      if (editId) {
        const plat = els.formEditPlatform.value || 'threads';
        if (mtype === 'CAROUSEL') {
          if (state.carouselUrls.length < 2) {
            throw new Error('Carrossel exige pelo menos 2 imagens.');
          }
          const maxAllowed = plat === 'threads' ? 20 : 10;
          if (state.carouselUrls.length > maxAllowed) {
            throw new Error(`Carrossel no ${PLATFORM_NAMES[plat] || plat} suporta no máximo ${maxAllowed} imagens.`);
          }
        }
        const payload = {
          title: els.formTitle.value.trim(),
          caption: els.formCaption.value.trim(),
          media_type: mtype,
          video_url: mtype === 'VIDEO' ? els.formVideoUrl.value.trim() : null,
          cover_url: mtype === 'VIDEO' ? (els.formCoverUrl.value.trim() || null) : null,
          image_url: mtype === 'IMAGE' ? els.formImageUrl.value.trim() : null,
          image_urls: mtype === 'CAROUSEL' ? [...state.carouselUrls] : [],
          share_to_feed: els.formShareToFeed.checked,
          due_at_utc: brtInputValueToUtcIso(els.formDueBrt.value),
        };
        await api(`/api/posts/${editId}`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        });
        toast('Agendamento atualizado!');
      } else {
        const boxes = Array.from(els.multiTargetsContainer.querySelectorAll('.target-box'));
        if (!boxes.length) {
          throw new Error('Selecione ao menos 1 rede de destino.');
        }
        const targets = boxes.map((box) => {
          const plat = box.dataset.platform;
          const dueVal = box.querySelector('.target-due').value;
          const capVal = box.querySelector('.target-cap').value.trim();
          return {
            platform: plat,
            caption: capVal,
            due_at_utc: brtInputValueToUtcIso(dueVal),
          };
        });
        if (mtype === 'CAROUSEL') {
          if (state.carouselUrls.length < 2) {
            throw new Error('Carrossel exige pelo menos 2 imagens.');
          }
          const hasCap10 = targets.some((t) => ['instagram', 'facebook', 'tiktok'].includes(t.platform));
          const maxAllowed = hasCap10 ? 10 : 20;
          if (state.carouselUrls.length > maxAllowed) {
            throw new Error(`Carrossel para Instagram/Facebook/TikTok suporta no máximo ${maxAllowed} imagens (atual: ${state.carouselUrls.length}).`);
          }
        }
        const payload = {
          title: els.formTitle.value.trim(),
          media_type: mtype,
          video_url: mtype === 'VIDEO' ? els.formVideoUrl.value.trim() : null,
          cover_url: mtype === 'VIDEO' ? (els.formCoverUrl.value.trim() || null) : null,
          image_url: mtype === 'IMAGE' ? els.formImageUrl.value.trim() : null,
          image_urls: mtype === 'CAROUSEL' ? [...state.carouselUrls] : null,
          share_to_feed: els.formShareToFeed.checked,
          targets,
        };
        if (els.formCutId.value.trim()) {
          payload.cut_id = els.formCutId.value.trim();
        }
        const res = await api('/api/posts/multi', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        toast(`Agendamento salvo em ${(res.posts || targets).length} rede(s)!`);
      }
      closePostModal();
      await refreshAll();
    } catch (err) {
      els.modalError.textContent = err.message;
      els.modalError.classList.remove('hidden');
    } finally {
      els.modalSaveBtn.disabled = false;
    }
  };

  els.tabsNav.onclick = (e) => {
    const btn = e.target.closest('.tab');
    if (!btn) return;
    state.activeTab = btn.dataset.tab;
    for (const t of els.tabsNav.querySelectorAll('.tab')) {
      t.classList.toggle('active', t === btn);
    }
    refreshAll();
  };

  els.platFilterGroup.onclick = (e) => {
    const btn = e.target.closest('.plat-filter');
    if (!btn) return;
    state.activePlatform = btn.dataset.platform || 'all';
    for (const b of els.platFilterGroup.querySelectorAll('.plat-filter')) {
      b.classList.toggle('active', b === btn);
    }
    refreshAll();
  };

  document.querySelectorAll('.kpi-card').forEach((card) => {
    card.onclick = () => {
      const targetTab = card.dataset.statusJump;
      if (!targetTab) return;
      state.activeTab = targetTab;
      for (const t of els.tabsNav.querySelectorAll('.tab')) {
        t.classList.toggle('active', t.dataset.tab === targetTab);
      }
      refreshAll();
    };
  });

  let searchTimer = null;
  els.searchInput.oninput = () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.searchQuery = els.searchInput.value.trim();
      refreshAll();
    }, 220);
  };

  els.reloadBtn.onclick = () => {
    if (state.activeTab === 'social') {
      state.socialData = null;
    }
    refreshAll();
  };

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.getRegistrations()
      .then((regs) =>
        Promise.all(
          regs
            .filter((r) => !(r.active && r.active.scriptURL && r.active.scriptURL.includes('v=20261204v7')))
            .map((r) => r.unregister())
        )
      )
      .then(() => navigator.serviceWorker.register('/sw.js?v=20261204v7', { scope: '/', updateViaCache: 'none' }))
      .catch(() => {});
  }

  async function init() {
    try {
      const me = await api('/api/auth/me');
      if (me.authenticated) {
        showApp();
        await refreshAll();
        setInterval(() => {
          const modalClosed = els.postModal.classList.contains('hidden');
          const safeTab = !['social', 'config'].includes(state.activeTab);
          if (state.authenticated && modalClosed && safeTab) {
            refreshAll();
          }
        }, 45000);
        return;
      }
    } catch {
      // Ignore boot errors and fallback to login
    }
    showLogin();
  }

  init();
})();
