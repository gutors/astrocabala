/* Lógica de instalação PWA da AstroCabala:
 * - Registra o Service Worker (/sw.js)
 * - Captura beforeinstallprompt (1 clique no Android / Desktop Chromium)
 * - Exibe tutorial visual adaptado para iPhone/iPad (Safari, Chrome, WhatsApp/Instagram) e outros navegadores
 * - Oculta os botões automaticamente quando o app já está rodando instalado (standalone)
 */
(function () {
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    return;
  }

  var deferredPrompt = null;
  var modalBackdrop = null;
  var lastTrigger = null;

  var ICON_SHARE_IOS =
    '<span class="pwa-step-icon-chip" aria-hidden="true">' +
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M12 3v12"></path>' +
    '<polyline points="8 7 12 3 16 7"></polyline>' +
    '<path d="M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"></path>' +
    '</svg>' +
    '</span>';

  var ICON_ADD_HOME =
    '<span class="pwa-step-icon-chip" aria-hidden="true">' +
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">' +
    '<rect x="3" y="3" width="18" height="18" rx="4"></rect>' +
    '<line x1="12" y1="8" x2="12" y2="16"></line>' +
    '<line x1="8" y1="12" x2="16" y2="12"></line>' +
    '</svg>' +
    '</span>';

  var ICON_MORE_ANDROID =
    '<span class="pwa-step-icon-chip" aria-hidden="true">' +
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor">' +
    '<circle cx="12" cy="5" r="2"></circle>' +
    '<circle cx="12" cy="12" r="2"></circle>' +
    '<circle cx="12" cy="19" r="2"></circle>' +
    '</svg>' +
    '</span>';

  var ICON_DESKTOP_INSTALL =
    '<span class="pwa-step-icon-chip" aria-hidden="true">' +
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>' +
    '<polyline points="7 10 12 15 17 10"></polyline>' +
    '<line x1="12" y1="15" x2="12" y2="3"></line>' +
    '</svg>' +
    '</span>';

  function isStandalone() {
    if (window.navigator.standalone === true) {
      return true;
    }
    if (window.matchMedia) {
      return (
        window.matchMedia('(display-mode: standalone)').matches ||
        window.matchMedia('(display-mode: window-controls-overlay)').matches
      );
    }
    return false;
  }

  function detectEnvironment() {
    var ua = window.navigator.userAgent || '';
    var platform = window.navigator.platform || '';
    var maxTouch = window.navigator.maxTouchPoints || 0;

    var isIOS =
      /iPad|iPhone|iPod/.test(ua) ||
      (platform === 'MacIntel' && maxTouch > 1);
    var isAndroid = /Android/i.test(ua);
    var isInApp =
      /FBAN|FBAV|Instagram|WhatsApp|Line\/|MicroMessenger|LinkedInApp|TikTok|BytedanceWebview/i.test(ua);
    var isIOSChrome = isIOS && /CriOS/i.test(ua);
    var isIOSEdge = isIOS && /EdgiOS/i.test(ua);
    var isIOSFirefox = isIOS && /FxiOS/i.test(ua);
    var isIOSSafari =
      isIOS &&
      /Safari/i.test(ua) &&
      !isIOSChrome &&
      !isIOSEdge &&
      !isIOSFirefox &&
      !/OPiOS/i.test(ua);
    var isMacSafari =
      !isIOS &&
      /Macintosh/i.test(ua) &&
      /Safari/i.test(ua) &&
      !/Chrome|Chromium|Edg|OPR|Firefox/i.test(ua);

    return {
      isIOS: isIOS,
      isAndroid: isAndroid,
      isInApp: isInApp,
      isIOSChrome: isIOSChrome,
      isIOSEdge: isIOSEdge,
      isIOSFirefox: isIOSFirefox,
      isIOSSafari: isIOSSafari,
      isMacSafari: isMacSafari,
    };
  }

  function getTriggers() {
    return Array.prototype.slice.call(
      document.querySelectorAll('[data-pwa-install-trigger]')
    );
  }

  function syncTriggerVisibility() {
    var installed = isStandalone();
    var triggers = getTriggers();
    for (var i = 0; i < triggers.length; i += 1) {
      triggers[i].hidden = installed;
    }
  }

  function closeMobileDrawerIfOpen() {
    var drawer = document.getElementById('mobile-drawer');
    var closeBtn = document.getElementById('mobile-drawer-close');
    if (drawer && !drawer.hidden && closeBtn) {
      closeBtn.click();
    }
  }

  function getBrandName() {
    if (document.body && document.body.dataset && document.body.dataset.brandName) {
      return document.body.dataset.brandName;
    }
    return 'AstroCabala';
  }

  function getBrandIcon() {
    if (document.body && document.body.dataset && document.body.dataset.brandIcon) {
      return document.body.dataset.brandIcon;
    }
    return '/static/icons/icon-192.png';
  }

  function escapeHtmlText(text) {
    return String(text || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function buildTutorialContent(context) {
    var env = detectEnvironment();
    var isClient = context === 'client';
    var brandName = getBrandName();
    var safeBrand = escapeHtmlText(brandName);
    var intro = isClient
      ? 'Salve seu mapa na tela inicial do celular para abrir com um toque sempre que quiser.'
      : 'Adicione ' + brandName + ' à tela inicial para abrir com um toque, como um aplicativo de verdade.';

    var callout = '';
    var steps = [];
    var tip = '';
    var showCopyLink = false;

    if (env.isInApp) {
      callout =
        'Você abriu este link dentro de outro aplicativo (como WhatsApp ou Instagram). ' +
        'Para instalar, primeiro abra esta página no navegador do seu celular.';
      if (env.isIOS) {
        steps = [
          'Toque no ícone do <strong>Safari</strong> (bússola) ou nos <strong>três pontinhos</strong> para escolher <strong>Abrir no Safari</strong>.',
          'Já no Safari, toque em <strong>Compartilhar</strong> ' + ICON_SHARE_IOS + ' na barra inferior.',
          'Escolha <strong>Adicionar à Tela de Início</strong> ' + ICON_ADD_HOME + ' e toque em <strong>Adicionar</strong>.',
        ];
      } else {
        steps = [
          'Toque no menu ' + ICON_MORE_ANDROID + ' no canto superior direito e escolha <strong>Abrir no Chrome</strong>.',
          'Já no Chrome, toque novamente em <strong>Instalar aplicativo</strong> (ou no menu ' + ICON_MORE_ANDROID + ' → <strong>Instalar aplicativo</strong>).',
        ];
      }
      showCopyLink = true;
    } else if (env.isIOSSafari) {
      steps = [
        'Toque no botão <strong>Compartilhar</strong> ' + ICON_SHARE_IOS + ' na barra inferior do Safari.',
        'Role as opções para baixo e toque em <strong>Adicionar à Tela de Início</strong> ' + ICON_ADD_HOME + '.',
        'Toque em <strong>Adicionar</strong> no canto superior direito. O ícone de ' + safeBrand + ' vai aparecer na sua tela inicial.',
      ];
      if (!isClient) {
        tip = 'Dica: na primeira vez que abrir pelo ícone instalado no iPhone, basta fazer login uma vez — sua sessão fica salva por 30 dias.';
      }
    } else if (env.isIOSChrome || env.isIOSEdge) {
      steps = [
        'Toque no botão <strong>Compartilhar</strong> ' + ICON_SHARE_IOS + ' no <strong>canto superior direito</strong>, na barra de endereço.',
        'Role a lista e toque em <strong>Adicionar à Tela de Início</strong> ' + ICON_ADD_HOME + '.',
        'Toque em <strong>Adicionar</strong> para concluir. O ícone de ' + safeBrand + ' vai aparecer na sua tela inicial.',
      ];
      if (!isClient) {
        tip = 'Dica: na primeira vez que abrir pelo ícone instalado no iPhone, basta fazer login uma vez — sua sessão fica salva por 30 dias.';
      }
    } else if (env.isIOS) {
      callout =
        'No iPhone e no iPad, a instalação na tela inicial funciona melhor pelo Safari ou pelo Chrome.';
      steps = [
        'Copie o endereço abaixo e abra no <strong>Safari</strong>.',
        'Toque em <strong>Compartilhar</strong> ' + ICON_SHARE_IOS + ' e escolha <strong>Adicionar à Tela de Início</strong> ' + ICON_ADD_HOME + '.',
        'Toque em <strong>Adicionar</strong> no canto superior direito.',
      ];
      showCopyLink = true;
    } else if (env.isAndroid) {
      steps = [
        'Toque no menu do navegador ' + ICON_MORE_ANDROID + ' no canto superior direito.',
        'Toque em <strong>Instalar aplicativo</strong> ou <strong>Adicionar à tela inicial</strong>.',
        'Confirme em <strong>Instalar</strong>. Em poucos segundos o ícone aparecerá junto dos seus apps.',
      ];
    } else if (env.isMacSafari) {
      steps = [
        'No menu superior do Safari, clique em <strong>Arquivo</strong> (ou no botão <strong>Compartilhar</strong> ' + ICON_SHARE_IOS + ').',
        'Escolha <strong>Adicionar ao Dock</strong> e clique em <strong>Adicionar</strong>.',
      ];
    } else {
      steps = [
        'Procure o ícone de <strong>instalar</strong> ' + ICON_DESKTOP_INSTALL + ' no canto direito da barra de endereço do navegador (Chrome ou Edge).',
        'Se preferir, abra o menu ' + ICON_MORE_ANDROID + ' e escolha <strong>Salvar e compartilhar → Instalar página como aplicativo</strong>.',
        'Clique em <strong>Instalar</strong> para criar o atalho de ' + safeBrand + '.',
      ];
    }

    return {
      title: isClient ? 'Instalar seu mapa como app' : 'Instalar ' + brandName,
      subtitle: 'Acesso rápido direto da tela inicial',
      intro: intro,
      callout: callout,
      steps: steps,
      tip: tip,
      showCopyLink: showCopyLink,
    };
  }

  function ensureModal() {
    if (modalBackdrop) {
      return modalBackdrop;
    }

    modalBackdrop = document.createElement('dialog');
    modalBackdrop.className = 'pwa-modal';
    modalBackdrop.id = 'pwa-install-modal';
    modalBackdrop.setAttribute('closedby', 'any');
    modalBackdrop.setAttribute('aria-labelledby', 'pwa-modal-title');

    var brandIcon = escapeHtmlText(getBrandIcon());
    var brandName = escapeHtmlText(getBrandName());
    modalBackdrop.innerHTML =
      '<div class="pwa-modal-handle" aria-hidden="true"></div>' +
      '<div class="pwa-modal-head">' +
        '<div class="pwa-modal-brand">' +
          '<img class="pwa-modal-app-icon" src="' + brandIcon + '" width="48" height="48" alt="">' +
          '<div>' +
            '<h2 class="pwa-modal-title" id="pwa-modal-title">Instalar ' + brandName + '</h2>' +
            '<p class="pwa-modal-subtitle" id="pwa-modal-subtitle"></p>' +
          '</div>' +
        '</div>' +
        '<button type="button" class="pwa-modal-close" id="pwa-modal-close" aria-label="Fechar instruções">' +
          '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
            '<line x1="18" y1="6" x2="6" y2="18"></line>' +
            '<line x1="6" y1="6" x2="18" y2="18"></line>' +
          '</svg>' +
        '</button>' +
      '</div>' +
      '<p class="pwa-modal-intro" id="pwa-modal-intro"></p>' +
      '<p class="pwa-modal-callout" id="pwa-modal-callout" hidden></p>' +
      '<ol class="pwa-steps" id="pwa-modal-steps"></ol>' +
      '<p class="pwa-modal-tip" id="pwa-modal-tip" hidden></p>' +
      '<div class="pwa-modal-actions" id="pwa-modal-actions"></div>';

    document.body.appendChild(modalBackdrop);

    var closeBtn = document.getElementById('pwa-modal-close');
    if (closeBtn) {
      closeBtn.addEventListener('click', closeModal);
    }

    if (!('closedBy' in HTMLDialogElement.prototype)) {
      var outside = function (event) {
        var rect = modalBackdrop.getBoundingClientRect();
        return (
          event.clientX < rect.left ||
          event.clientX > rect.right ||
          event.clientY < rect.top ||
          event.clientY > rect.bottom
        );
      };
      var pressedOutside = false;
      modalBackdrop.addEventListener('pointerdown', function (event) {
        pressedOutside = outside(event);
      });
      modalBackdrop.addEventListener('pointerup', function (event) {
        if (pressedOutside && outside(event)) {
          closeModal();
        }
      });
    }

    return modalBackdrop;
  }

  function closeModal() {
    if (!modalBackdrop || !modalBackdrop.open) {
      return;
    }
    modalBackdrop.close();
  }

  function openTutorialModal(context) {
    var backdrop = ensureModal();
    var data = buildTutorialContent(context);

    var titleEl = document.getElementById('pwa-modal-title');
    var subtitleEl = document.getElementById('pwa-modal-subtitle');
    var introEl = document.getElementById('pwa-modal-intro');
    var calloutEl = document.getElementById('pwa-modal-callout');
    var stepsEl = document.getElementById('pwa-modal-steps');
    var tipEl = document.getElementById('pwa-modal-tip');
    var actionsEl = document.getElementById('pwa-modal-actions');

    titleEl.textContent = data.title;
    subtitleEl.textContent = data.subtitle;
    introEl.textContent = data.intro;

    if (data.callout) {
      calloutEl.textContent = data.callout;
      calloutEl.hidden = false;
    } else {
      calloutEl.hidden = true;
    }

    stepsEl.replaceChildren();
    for (var i = 0; i < data.steps.length; i += 1) {
      var li = document.createElement('li');
      li.className = 'pwa-step';
      li.innerHTML =
        '<span class="pwa-step-num" aria-hidden="true">' + (i + 1) + '</span>' +
        '<span class="pwa-step-body">' + data.steps[i] + '</span>';
      stepsEl.appendChild(li);
    }

    if (data.tip) {
      tipEl.textContent = data.tip;
      tipEl.hidden = false;
    } else {
      tipEl.hidden = true;
    }

    actionsEl.replaceChildren();
    if (data.showCopyLink && navigator.clipboard && navigator.clipboard.writeText) {
      var copyBtn = document.createElement('button');
      copyBtn.type = 'button';
      copyBtn.className = 'pwa-modal-btn is-secondary';
      copyBtn.textContent = 'Copiar link';
      copyBtn.addEventListener('click', function () {
        navigator.clipboard.writeText(window.location.href).then(function () {
          copyBtn.textContent = 'Link copiado!';
          window.setTimeout(function () {
            copyBtn.textContent = 'Copiar link';
          }, 2200);
        });
      });
      actionsEl.appendChild(copyBtn);
    }

    var doneBtn = document.createElement('button');
    doneBtn.type = 'button';
    doneBtn.className = 'pwa-modal-btn';
    doneBtn.textContent = 'Entendi';
    doneBtn.addEventListener('click', closeModal);
    actionsEl.appendChild(doneBtn);

    if (!backdrop.open) {
      backdrop.showModal();
    }

    var closeBtn = document.getElementById('pwa-modal-close');
    if (closeBtn) {
      closeBtn.focus();
    }
  }

  function handleInstallClick(trigger) {
    lastTrigger = trigger;
    var context = trigger.getAttribute('data-pwa-install-context') || 'portal';
    closeMobileDrawerIfOpen();

    if (deferredPrompt) {
      var promptEvent = deferredPrompt;
      deferredPrompt = null;
      promptEvent.prompt();
      promptEvent.userChoice.then(function (choiceResult) {
        if (choiceResult && choiceResult.outcome === 'accepted') {
          syncTriggerVisibility();
        }
      }).catch(function () {
        openTutorialModal(context);
      });
      return;
    }

    openTutorialModal(context);
  }

  function bindTriggers() {
    var triggers = getTriggers();
    for (var i = 0; i < triggers.length; i += 1) {
      (function (trigger) {
        trigger.addEventListener('click', function () {
          handleInstallClick(trigger);
        });
      })(triggers[i]);
    }
    syncTriggerVisibility();
  }

  window.addEventListener('beforeinstallprompt', function (event) {
    event.preventDefault();
    deferredPrompt = event;
    syncTriggerVisibility();
  });

  window.addEventListener('appinstalled', function () {
    deferredPrompt = null;
    closeModal();
    syncTriggerVisibility();
  });

  if (window.matchMedia) {
    var standaloneQuery = window.matchMedia('(display-mode: standalone)');
    if (standaloneQuery.addEventListener) {
      standaloneQuery.addEventListener('change', syncTriggerVisibility);
    }
  }

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () {
        /* Falha silenciosa em ambientes sem HTTPS (ex.: IP de rede local). */
      });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bindTriggers);
  } else {
    bindTriggers();
  }
})();
