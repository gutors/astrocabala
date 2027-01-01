(function () {
  var backdrop = document.getElementById('delivery-modal-backdrop');
  if (!backdrop) {
    return;
  }

  var chartId = backdrop.getAttribute('data-chart-id');
  var csrf = backdrop.getAttribute('data-csrf') || '';
  var closeBtn = document.getElementById('delivery-modal-close');
  var emailInput = document.getElementById('delivery-input-email');
  var whatsappInput = document.getElementById('delivery-input-whatsapp');
  var noteInput = document.getElementById('delivery-input-note');
  var hubUrlText = document.getElementById('delivery-hub-url-text');
  var copyHubBtn = document.getElementById('delivery-copy-hub-btn');
  var previewLink = document.getElementById('delivery-preview-client-link');
  var feedbackEl = document.getElementById('delivery-feedback');
  var historySection = document.getElementById('delivery-history-section');
  var historyList = document.getElementById('delivery-history-list');
  var actionButtons = Array.prototype.slice.call(
    backdrop.querySelectorAll('[data-delivery-channel]')
  );

  var checkboxes = {
    natal_pdf: document.getElementById('delivery-check-natal-pdf'),
    astro_map: document.getElementById('delivery-check-astro-map'),
    astro_pdf: document.getElementById('delivery-check-astro-pdf'),
    transits: document.getElementById('delivery-check-transits'),
  };
  var cards = {
    natal_pdf: document.getElementById('delivery-card-natal-pdf'),
    astro_map: document.getElementById('delivery-card-astro-map'),
    astro_pdf: document.getElementById('delivery-card-astro-pdf'),
    transits: document.getElementById('delivery-card-transits'),
  };
  var pills = {
    natal_pdf: document.getElementById('delivery-pill-natal-pdf'),
    astro_map: document.getElementById('delivery-pill-astro-map'),
    astro_pdf: document.getElementById('delivery-pill-astro-pdf'),
    transits: document.getElementById('delivery-pill-transits'),
  };

  var currentHubUrl = '';
  var lastFocusedElement = null;

  function setFeedback(kind, html) {
    feedbackEl.className = 'delivery-feedback is-' + kind;
    feedbackEl.innerHTML = html;
    feedbackEl.hidden = false;
  }

  function clearFeedback() {
    feedbackEl.hidden = true;
    feedbackEl.innerHTML = '';
  }

  function escapeHtml(text) {
    var div = document.createElement('div');
    div.textContent = text || '';
    return div.innerHTML;
  }

  function formatDateTime(iso) {
    if (!iso) {
      return '';
    }
    var date = new Date(iso);
    if (isNaN(date.getTime())) {
      return iso;
    }
    return date.toLocaleString('pt-BR', {
      day: '2-digit',
      month: '2-digit',
      year: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    });
  }

  function setHubUrl(url) {
    currentHubUrl = url || '';
    if (currentHubUrl) {
      hubUrlText.textContent = currentHubUrl;
      copyHubBtn.hidden = false;
      previewLink.href = currentHubUrl;
      previewLink.hidden = false;
    } else {
      hubUrlText.textContent = 'Será gerado automaticamente no primeiro envio';
      copyHubBtn.hidden = true;
      previewLink.hidden = true;
    }
  }

  function applyItemStatus(key, itemInfo, checked) {
    var checkbox = checkboxes[key];
    var card = cards[key];
    var pill = pills[key];
    if (!checkbox || !card || !pill) {
      return;
    }
    if (!itemInfo.available) {
      checkbox.checked = false;
      checkbox.disabled = true;
      card.classList.add('is-disabled');
      pill.className = 'delivery-pill delivery-pill-blocked';
      pill.textContent = 'Horário incerto';
      return;
    }
    checkbox.disabled = false;
    checkbox.checked = Boolean(checked);
    card.classList.remove('is-disabled');
    if (itemInfo.ready) {
      pill.className = 'delivery-pill delivery-pill-ready';
      pill.textContent = 'Pronto';
    } else {
      pill.className = 'delivery-pill delivery-pill-auto';
      pill.textContent = 'Gerado ao enviar';
    }
  }

  function renderHistory(deliveries) {
    if (!deliveries || !deliveries.length) {
      historySection.hidden = true;
      historyList.innerHTML = '';
      return;
    }
    historySection.hidden = false;
    historyList.innerHTML = deliveries.map(function (item) {
      var pillClass = 'delivery-pill-ready';
      if (item.status === 'failed') {
        pillClass = 'delivery-pill-blocked';
      } else if (item.status === 'partial') {
        pillClass = 'delivery-pill-auto';
      }
      return (
        '<li class="delivery-history-item">' +
          '<span class="delivery-history-badges">' +
            '<span class="delivery-pill delivery-pill-auto">' + escapeHtml(item.channel_label) + '</span>' +
            '<span class="delivery-pill ' + pillClass + '">' + escapeHtml(item.status_label) + '</span>' +
          '</span>' +
          '<span class="delivery-history-date">' + escapeHtml(formatDateTime(item.created_at)) + '</span>' +
        '</li>'
      );
    }).join('');
  }

  function loadState() {
    return fetch('/api/mapas/' + chartId + '/entrega', {
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    })
      .then(function (resp) {
        return resp.json().then(function (data) {
          if (!resp.ok) {
            throw new Error(data.error || 'Não foi possível carregar os dados de entrega.');
          }
          return data;
        });
      })
      .then(function (data) {
        emailInput.value = (data.contact && data.contact.client_email) || '';
        whatsappInput.value = (data.contact && data.contact.client_whatsapp) || '';
        if (typeof window.syncPhoneDdiInput === 'function') {
          window.syncPhoneDdiInput(whatsappInput);
        }
        noteInput.value = (data.hub && data.hub.personal_note) || '';
        setHubUrl(data.hub && data.hub.hub_url);

        applyItemStatus('natal_pdf', data.items.natal_pdf, data.hub.include_natal_pdf);
        applyItemStatus('astro_map', data.items.astro_map, data.hub.include_astro_map);
        applyItemStatus('astro_pdf', data.items.astro_pdf, data.hub.include_astro_pdf);
        applyItemStatus('transits', data.items.transits, data.hub.include_transits);

        renderHistory(data.deliveries);
      })
      .catch(function (err) {
        setFeedback('error', escapeHtml(err.message));
      });
  }

  function setBusy(busy) {
    actionButtons.forEach(function (btn) {
      btn.disabled = busy;
    });
  }

  function sendDelivery(channel) {
    clearFeedback();
    var waWindow = null;
    if (channel === 'whatsapp' || channel === 'both') {
      waWindow = window.open('', '_blank');
      if (waWindow) {
        try {
          waWindow.opener = null;
        } catch (_err) {
          // Alguns navegadores restringem escrita em opener
        }
      }
    }

    var params = new URLSearchParams();
    params.set('csrf', csrf);
    params.set('channel', channel);
    params.set('client_email', emailInput.value.trim());
    params.set('client_whatsapp', whatsappInput.value.trim());
    params.set('personal_note', noteInput.value.trim());
    params.set('include_natal_pdf', checkboxes.natal_pdf.checked ? '1' : '0');
    params.set('include_astro_map', checkboxes.astro_map.checked ? '1' : '0');
    params.set('include_astro_pdf', checkboxes.astro_pdf.checked ? '1' : '0');
    params.set('include_transits', checkboxes.transits.checked ? '1' : '0');

    setBusy(true);
    fetch('/api/mapas/' + chartId + '/entrega/enviar', {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
        Accept: 'application/json',
      },
      body: params.toString(),
    })
      .then(function (resp) {
        return resp.json().then(function (data) {
          return { status: resp.status, ok: resp.ok, data: data };
        });
      })
      .then(function (res) {
        var data = res.data || {};
        if (!res.ok) {
          if (waWindow && !waWindow.closed) {
            waWindow.close();
          }
          setFeedback(
            'error',
            escapeHtml(data.error || data.email_error || 'Não foi possível concluir o envio.')
          );
          return;
        }

        if (data.hub_url) {
          setHubUrl(data.hub_url);
        }

        var waFallbackHtml = '';
        if (data.whatsapp_url) {
          if (waWindow && !waWindow.closed) {
            waWindow.location.href = data.whatsapp_url;
          }
          waFallbackHtml =
            '<div><a class="delivery-wa-fallback" href="' +
            escapeHtml(data.whatsapp_url) +
            '" target="_blank" rel="noopener noreferrer">Abrir conversa no WhatsApp</a></div>';
        } else if (waWindow && !waWindow.closed) {
          waWindow.close();
        }

        if (channel === 'email') {
          setFeedback(
            'success',
            '<strong>E-mail enviado com sucesso!</strong> A Central de Entrega já está ativa para o cliente.'
          );
        } else if (channel === 'whatsapp') {
          setFeedback(
            'success',
            '<strong>WhatsApp pronto em 1 clique!</strong> Se a aba não abriu automaticamente, use o botão abaixo:' +
              waFallbackHtml
          );
        } else if (data.email_sent) {
          setFeedback(
            'success',
            '<strong>E-mail enviado e WhatsApp pronto!</strong> Caso o navegador tenha bloqueado a aba, clique abaixo:' +
              waFallbackHtml
          );
        } else {
          setFeedback(
            'warning',
            '<strong>Entrega parcial:</strong> o e-mail falhou (' +
              escapeHtml(data.email_error || 'erro no provedor') +
              '), mas a Central de Entrega e o link do WhatsApp estão prontos:' +
              waFallbackHtml
          );
        }

        loadState();
      })
      .catch(function (err) {
        if (waWindow && !waWindow.closed) {
          waWindow.close();
        }
        setFeedback('error', escapeHtml(err.message || 'Erro de conexão ao enviar.'));
      })
      .finally(function () {
        setBusy(false);
      });
  }

  function closeMobileDrawerIfOpen() {
    var drawer = document.getElementById('mobile-drawer');
    var drawerBackdrop = document.getElementById('mobile-drawer-backdrop');
    var menuTrigger = document.getElementById('mobile-menu-trigger');
    if (drawer && !drawer.hidden) {
      drawer.hidden = true;
      if (drawerBackdrop) {
        drawerBackdrop.hidden = true;
      }
      if (menuTrigger) {
        menuTrigger.setAttribute('aria-expanded', 'false');
      }
    }
  }

  function openModal() {
    lastFocusedElement = document.activeElement;
    closeMobileDrawerIfOpen();
    clearFeedback();
    backdrop.hidden = false;
    document.body.style.overflow = 'hidden';
    loadState();
    if (closeBtn) {
      closeBtn.focus();
    }
  }

  function closeModal() {
    backdrop.hidden = true;
    document.body.style.overflow = '';
    if (lastFocusedElement && typeof lastFocusedElement.focus === 'function') {
      lastFocusedElement.focus();
    }
  }

  document.querySelectorAll('[data-open-delivery-modal]').forEach(function (btn) {
    btn.addEventListener('click', openModal);
  });

  document.querySelectorAll('[data-open-delivery-hub-preview]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      closeMobileDrawerIfOpen();
      if (currentHubUrl) {
        window.open(currentHubUrl, '_blank', 'noopener,noreferrer');
        return;
      }
      var previewWin = window.open('', '_blank');
      if (previewWin) {
        try {
          previewWin.opener = null;
        } catch (_err) {
          // Ignora restrição de opener
        }
      }
      fetch('/api/mapas/' + chartId + '/entrega', {
        credentials: 'same-origin',
        headers: { Accept: 'application/json' },
      })
        .then(function (resp) {
          return resp.ok ? resp.json() : null;
        })
        .then(function (data) {
          if (data && data.hub && data.hub.hub_url) {
            setHubUrl(data.hub.hub_url);
            if (previewWin && !previewWin.closed) {
              previewWin.location.href = data.hub.hub_url;
            } else {
              window.open(data.hub.hub_url, '_blank', 'noopener,noreferrer');
            }
          } else {
            if (previewWin && !previewWin.closed) {
              previewWin.close();
            }
            openModal();
          }
        })
        .catch(function () {
          if (previewWin && !previewWin.closed) {
            previewWin.close();
          }
          openModal();
        });
    });
  });

  if (closeBtn) {
    closeBtn.addEventListener('click', closeModal);
  }

  backdrop.addEventListener('click', function (event) {
    if (event.target === backdrop) {
      closeModal();
    }
  });

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && !backdrop.hidden) {
      closeModal();
    }
  });

  actionButtons.forEach(function (btn) {
    btn.addEventListener('click', function () {
      sendDelivery(btn.getAttribute('data-delivery-channel'));
    });
  });

  if (copyHubBtn) {
    copyHubBtn.addEventListener('click', function () {
      if (!currentHubUrl || !navigator.clipboard) {
        return;
      }
      navigator.clipboard.writeText(currentHubUrl).then(function () {
        var oldText = copyHubBtn.textContent;
        copyHubBtn.textContent = 'Link copiado!';
        setTimeout(function () {
          copyHubBtn.textContent = oldText;
        }, 1800);
      });
    });
  }
})();
