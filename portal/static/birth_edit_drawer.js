(function () {
  var drawer = document.getElementById('birth-edit-drawer');
  var form = document.getElementById('birth-edit-form');
  var loadingBox = document.getElementById('birth-edit-loading');
  var errorBox = document.getElementById('birth-edit-error');
  var subtitleEl = document.getElementById('birth-edit-subtitle');
  var closeBtn = document.getElementById('birth-edit-close');
  var cancelBtn = document.getElementById('birth-edit-cancel');
  var submitBtn = document.getElementById('birth-edit-submit');

  if (!drawer || !form) {
    return;
  }

  var returnToInput = document.getElementById('bed-return-to');
  var nameInput = document.getElementById('bed-name');
  var clientEmailInput = document.getElementById('bed-client-email');
  var clientWhatsappInput = document.getElementById('bed-client-whatsapp');
  var genderFemale = document.getElementById('bed-gender-female');
  var genderMale = document.getElementById('bed-gender-male');
  var certaintyInput = document.getElementById('bed-time-certainty');
  var certaintyToggle = document.getElementById('bed-certainty-toggle');
  var certaintyBox = document.getElementById('bed-certainty-box');
  var certaintyPills = Array.prototype.slice.call(
    drawer.querySelectorAll('.bed-micro-pill[data-certainty]')
  );
  var birthDateInput = document.getElementById('bed-birth-date');
  var birthTimeInput = document.getElementById('bed-birth-time');
  var startField = document.getElementById('bed-start-field');
  var startLabel = document.getElementById('bed-start-label');
  var endFields = document.getElementById('bed-end-fields');
  var endTimeInput = document.getElementById('bed-end-time');
  var endDateInput = document.getElementById('bed-end-date');
  var unknownNote = document.getElementById('bed-unknown-note');

  var dstStartNotice = document.getElementById('bed-dst-start-notice');
  var dstStartOptions = document.getElementById('bed-dst-start-options');
  var dstEndNotice = document.getElementById('bed-dst-end-notice');
  var dstEndOptions = document.getElementById('bed-dst-end-options');
  var selectedUtcInput = document.getElementById('bed-selected-utc');
  var selectedEndUtcInput = document.getElementById('bed-selected-end-utc');

  var historicalNotice = document.getElementById('bed-historical-notice');
  var historicalToggle = document.getElementById('bed-historical-toggle');
  var historicalFields = document.getElementById('bed-historical-fields');
  var offsetMinutesSelect = document.getElementById('bed-offset-minutes');
  var historicalReviewInput = document.getElementById('bed-historical-review');
  var historicalSourceInput = document.getElementById('bed-historical-source');
  var coversWindowInput = document.getElementById('bed-covers-window');

  var keepLocationInput = document.getElementById('bed-keep-location');
  var locationIdInput = document.getElementById('bed-location-id');
  var manualFlagInput = document.getElementById('bed-manual-flag');
  var manualConfirmedInput = document.getElementById('bed-manual-confirmed');

  var citySelectedBox = document.getElementById('bed-city-selected');
  var citySelectedName = document.getElementById('bed-city-selected-name');
  var citySelectedMeta = document.getElementById('bed-city-selected-meta');
  var cityChangeBtn = document.getElementById('bed-city-change');
  var cityCombobox = document.getElementById('bed-city-combobox');
  var placeSearchInput = document.getElementById('bed-place-search');
  var placeResults = document.getElementById('bed-place-results');
  var restoreCityBtn = document.getElementById('bed-restore-city');
  var manualToggleBtn = document.getElementById('bed-manual-toggle');
  var manualBox = document.getElementById('bed-manual-box');
  var manualCancelBtn = document.getElementById('bed-manual-cancel');

  var manualNameInput = document.getElementById('bed-manual-name');
  var manualRegionInput = document.getElementById('bed-manual-region');
  var manualCountryInput = document.getElementById('bed-manual-country');
  var manualLatInput = document.getElementById('bed-manual-lat');
  var manualLngInput = document.getElementById('bed-manual-lng');
  var manualTzInput = document.getElementById('bed-manual-tz');

  var state = {
    isOpen: false,
    chartId: null,
    triggerEl: null,
    originalLocation: null,
    originalLocationLabel: '',
    activeTimezone: '',
    searchTimer: null,
    dstTimer: null
  };

  function showError(msg) {
    if (!errorBox) {
      return;
    }
    if (!msg) {
      errorBox.hidden = true;
      errorBox.textContent = '';
      return;
    }
    errorBox.textContent = msg;
    errorBox.hidden = false;
    errorBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function applyCertainty(mode, openSubBox) {
    certaintyInput.value = mode;
    certaintyPills.forEach(function (pill) {
      pill.classList.toggle('is-active', pill.getAttribute('data-certainty') === mode);
    });

    if (mode === 'unknown') {
      startField.hidden = true;
      birthTimeInput.required = false;
      endFields.hidden = true;
      endTimeInput.required = false;
      unknownNote.hidden = false;
      certaintyBox.hidden = false;
      certaintyToggle.textContent = 'Ocultar precisão do horário';
    } else if (mode === 'approximate') {
      startField.hidden = false;
      startLabel.textContent = 'Início da faixa';
      birthTimeInput.required = true;
      endFields.hidden = false;
      endTimeInput.required = true;
      unknownNote.hidden = true;
      certaintyBox.hidden = false;
      certaintyToggle.textContent = 'Ocultar precisão do horário';
    } else {
      startField.hidden = false;
      startLabel.textContent = 'Hora';
      birthTimeInput.required = true;
      endFields.hidden = true;
      endTimeInput.required = false;
      unknownNote.hidden = true;
      if (!openSubBox) {
        certaintyBox.hidden = true;
        certaintyToggle.textContent = 'Hora não é exata?';
      }
    }
    scheduleDstCheck();
  }

  function updateHistoricalNotice() {
    var val = birthDateInput.value || '';
    var year = parseInt(val.slice(0, 4), 10);
    if (!isNaN(year) && year < 1970) {
      historicalNotice.hidden = false;
    } else {
      historicalNotice.hidden = true;
      historicalFields.hidden = true;
      offsetMinutesSelect.value = '';
      historicalReviewInput.value = '';
      historicalSourceInput.value = '';
      coversWindowInput.value = '';
    }
  }

  function syncHistoricalHidden() {
    if (offsetMinutesSelect.value) {
      historicalReviewInput.value = 'correction';
      if (!historicalSourceInput.value) {
        historicalSourceInput.value = 'Ajuste informado pelo astrólogo';
      }
      coversWindowInput.value = certaintyInput.value === 'exact' ? '' : 'yes';
    } else {
      historicalReviewInput.value = '';
      coversWindowInput.value = '';
    }
  }

  function showSelectedCity(label, timezone) {
    citySelectedName.textContent = label || 'Localidade atual';
    citySelectedMeta.textContent = timezone ? 'Fuso: ' + timezone : '';
    citySelectedBox.hidden = false;
    cityCombobox.hidden = true;
    manualBox.hidden = true;
    placeResults.replaceChildren();
    state.activeTimezone = timezone || '';
    scheduleDstCheck();
  }

  function restoreOriginalCity() {
    if (!state.originalLocation) {
      return;
    }
    keepLocationInput.value = 'yes';
    locationIdInput.value = '';
    manualFlagInput.value = '';
    manualConfirmedInput.value = '';
    showSelectedCity(
      state.originalLocationLabel,
      state.originalLocation.timezone || ''
    );
  }

  function renderDstOptions(container, notice, options, radioName, hiddenInput, currentVal) {
    container.replaceChildren();
    if (!Array.isArray(options) || options.length < 2) {
      notice.hidden = true;
      if (hiddenInput) {
        hiddenInput.value = '';
      }
      return;
    }
    notice.hidden = false;
    var matched = false;
    options.forEach(function (opt, idx) {
      var label = document.createElement('label');
      label.className = 'bed-utc-option';
      var radio = document.createElement('input');
      radio.type = 'radio';
      radio.name = radioName;
      radio.value = opt.utc;
      if (currentVal && currentVal === opt.utc) {
        radio.checked = true;
        matched = true;
      } else if (!currentVal && idx === 0) {
        radio.checked = true;
        matched = true;
      }
      radio.addEventListener('change', function () {
        hiddenInput.value = radio.value;
      });
      var text = document.createElement('span');
      text.textContent = opt.label || opt.utc;
      label.appendChild(radio);
      label.appendChild(text);
      container.appendChild(label);
    });
    if (!matched && options[0]) {
      var firstRadio = container.querySelector('input[type="radio"]');
      if (firstRadio) {
        firstRadio.checked = true;
      }
      hiddenInput.value = options[0].utc;
    } else if (matched) {
      var checkedRadio = container.querySelector('input[type="radio"]:checked');
      if (checkedRadio) {
        hiddenInput.value = checkedRadio.value;
      }
    }
  }

  function checkDstAmbiguity() {
    var mode = certaintyInput.value;
    if (mode === 'unknown') {
      dstStartNotice.hidden = true;
      dstEndNotice.hidden = true;
      selectedUtcInput.value = '';
      selectedEndUtcInput.value = '';
      return;
    }
    var tz = state.activeTimezone;
    if (manualFlagInput.value === 'yes') {
      tz = (manualTzInput.value || '').trim();
    }
    var bDate = birthDateInput.value;
    var bTime = birthTimeInput.value;
    if (!tz || !bDate || !bTime) {
      dstStartNotice.hidden = true;
      dstEndNotice.hidden = true;
      return;
    }

    var params = new URLSearchParams();
    params.set('timezone', tz);
    params.set('birth_date', bDate);
    params.set('birth_time', bTime);
    if (mode === 'approximate' && endTimeInput.value) {
      params.set('end_date', endDateInput.value || bDate);
      params.set('end_time', endTimeInput.value);
    }

    fetch('/localidades/verificar-horario?' + params.toString(), {
      credentials: 'same-origin'
    })
      .then(function (res) {
        return res.ok ? res.json() : null;
      })
      .then(function (data) {
        if (!data) {
          return;
        }
        renderDstOptions(
          dstStartOptions,
          dstStartNotice,
          data.start_options || [],
          'bed_dst_start_choice',
          selectedUtcInput,
          selectedUtcInput.value
        );
        renderDstOptions(
          dstEndOptions,
          dstEndNotice,
          data.end_options || [],
          'bed_dst_end_choice',
          selectedEndUtcInput,
          selectedEndUtcInput.value
        );
      })
      .catch(function () {
        // Ignora falha silenciosa na verificação auxiliar de horário de verão.
      });
  }

  function scheduleDstCheck() {
    window.clearTimeout(state.dstTimer);
    state.dstTimer = window.setTimeout(checkDstAmbiguity, 220);
  }

  function populateForm(data) {
    form.action = '/mapas/' + data.chart_id + '/editar-dados';
    returnToInput.value = window.location.pathname || ('/mapas/' + data.chart_id);

    subtitleEl.textContent = [data.name, data.birth_label].filter(Boolean).join(' · ');
    nameInput.value = data.name || '';
    if (clientEmailInput) {
      clientEmailInput.value = data.client_email || '';
    }
    if (clientWhatsappInput) {
      clientWhatsappInput.value = data.client_whatsapp || '';
      if (typeof window.syncPhoneDdiInput === 'function') {
        window.syncPhoneDdiInput(clientWhatsappInput);
      }
    }
    if (data.gender === 'male') {
      genderMale.checked = true;
    } else {
      genderFemale.checked = true;
    }

    birthDateInput.value = data.birth_date || '';
    birthTimeInput.value = data.birth_time || '';
    endDateInput.value = data.end_date || '';
    endTimeInput.value = data.end_time || '';
    selectedUtcInput.value = data.selected_utc || '';
    selectedEndUtcInput.value = data.selected_end_utc || '';

    applyCertainty(data.time_certainty || 'exact', false);

    state.originalLocation = data.location || null;
    state.originalLocationLabel = data.location_label || '';

    manualNameInput.value = (data.location && data.location.name) || '';
    manualRegionInput.value = (data.location && data.location.region) || '';
    manualCountryInput.value = (data.location && data.location.country) || '';
    manualLatInput.value =
      data.location && data.location.latitude !== undefined ? data.location.latitude : '';
    manualLngInput.value =
      data.location && data.location.longitude !== undefined ? data.location.longitude : '';
    manualTzInput.value = (data.location && data.location.timezone) || '';

    restoreOriginalCity();
    updateHistoricalNotice();

    if (data.historical_review === 'correction' && data.offset_minutes) {
      offsetMinutesSelect.value = data.offset_minutes;
      historicalReviewInput.value = 'correction';
      historicalSourceInput.value = data.historical_source || '';
      coversWindowInput.value = data.covers_window ? 'yes' : '';
      historicalFields.hidden = false;
    } else {
      offsetMinutesSelect.value = '';
      historicalReviewInput.value = '';
      historicalSourceInput.value = '';
      coversWindowInput.value = '';
      historicalFields.hidden = true;
    }

    showError('');
  }

  function openDrawer(chartId, triggerEl) {
    if (!chartId) {
      return;
    }
    state.chartId = chartId;
    state.triggerEl = triggerEl || document.activeElement;
    state.isOpen = true;

    showError('');
    subtitleEl.textContent = 'Carregando dados do atendimento...';
    loadingBox.hidden = false;
    form.hidden = true;

    if (!drawer.open) {
      drawer.showModal();
    }

    fetch('/api/mapas/' + chartId + '/dados', {
      credentials: 'same-origin',
      headers: { Accept: 'application/json' }
    })
      .then(function (res) {
        if (!res.ok) {
          throw new Error('Não foi possível carregar os dados deste mapa.');
        }
        return res.json();
      })
      .then(function (data) {
        if (!state.isOpen || String(state.chartId) !== String(chartId)) {
          return;
        }
        populateForm(data);
        loadingBox.hidden = true;
        form.hidden = false;
        window.setTimeout(function () {
          if (birthTimeInput && !startField.hidden) {
            birthTimeInput.focus();
          } else if (nameInput) {
            nameInput.focus();
          }
        }, 60);
      })
      .catch(function (err) {
        loadingBox.hidden = true;
        form.hidden = false;
        showError(err && err.message ? err.message : 'Erro ao carregar dados.');
      });
  }

  function closeDrawer() {
    if (!state.isOpen && !drawer.open) {
      return;
    }
    state.isOpen = false;
    if (drawer.open) {
      drawer.close();
    }
  }

  drawer.addEventListener('close', function () {
    state.isOpen = false;
  });

  closeBtn.addEventListener('click', closeDrawer);
  cancelBtn.addEventListener('click', closeDrawer);

  if (!('closedBy' in HTMLDialogElement.prototype)) {
    var outside = function (event) {
      var rect = drawer.getBoundingClientRect();
      return (
        event.clientX < rect.left ||
        event.clientX > rect.right ||
        event.clientY < rect.top ||
        event.clientY > rect.bottom
      );
    };
    var pressedOutside = false;
    drawer.addEventListener('pointerdown', function (event) {
      pressedOutside = outside(event);
    });
    drawer.addEventListener('pointerup', function (event) {
      if (pressedOutside && outside(event)) {
        closeDrawer();
      }
    });
  }

  certaintyToggle.addEventListener('click', function () {
    var opening = certaintyBox.hidden;
    certaintyBox.hidden = !opening;
    certaintyToggle.textContent = opening
      ? 'Ocultar precisão do horário'
      : 'Hora não é exata?';
  });

  certaintyPills.forEach(function (pill) {
    pill.addEventListener('click', function () {
      applyCertainty(pill.getAttribute('data-certainty'), true);
      syncHistoricalHidden();
    });
  });

  birthDateInput.addEventListener('change', function () {
    updateHistoricalNotice();
    scheduleDstCheck();
  });
  birthTimeInput.addEventListener('change', scheduleDstCheck);
  endDateInput.addEventListener('change', scheduleDstCheck);
  endTimeInput.addEventListener('change', scheduleDstCheck);

  historicalToggle.addEventListener('click', function () {
    historicalFields.hidden = !historicalFields.hidden;
  });

  offsetMinutesSelect.addEventListener('change', syncHistoricalHidden);

  cityChangeBtn.addEventListener('click', function () {
    citySelectedBox.hidden = true;
    cityCombobox.hidden = false;
    manualBox.hidden = true;
    keepLocationInput.value = 'no';
    manualFlagInput.value = '';
    manualConfirmedInput.value = '';
    restoreCityBtn.hidden = !state.originalLocation;
    placeSearchInput.value = '';
    placeResults.replaceChildren();
    placeSearchInput.focus();
  });

  restoreCityBtn.addEventListener('click', restoreOriginalCity);

  manualToggleBtn.addEventListener('click', function () {
    cityCombobox.hidden = true;
    citySelectedBox.hidden = true;
    manualBox.hidden = false;
    keepLocationInput.value = 'no';
    locationIdInput.value = '';
    manualFlagInput.value = 'yes';
    manualConfirmedInput.value = 'yes';
    manualNameInput.focus();
  });

  manualCancelBtn.addEventListener('click', function () {
    manualBox.hidden = true;
    manualFlagInput.value = '';
    manualConfirmedInput.value = '';
    if (state.originalLocation) {
      restoreOriginalCity();
    } else {
      cityCombobox.hidden = false;
    }
  });

  placeSearchInput.addEventListener('input', function () {
    var q = placeSearchInput.value.trim();
    window.clearTimeout(state.searchTimer);
    if (q.length < 2) {
      placeResults.replaceChildren();
      return;
    }
    state.searchTimer = window.setTimeout(function () {
      fetch('/localidades?q=' + encodeURIComponent(q), {
        credentials: 'same-origin'
      })
        .then(function (res) {
          return res.ok ? res.json() : [];
        })
        .then(function (items) {
          placeResults.replaceChildren();
          if (!Array.isArray(items) || !items.length) {
            return;
          }
          items.slice(0, 12).forEach(function (loc) {
            var btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'bed-city-result-btn';
            var title = [loc.name, loc.region, loc.country].filter(Boolean).join(', ');
            btn.textContent = title;
            var meta = document.createElement('span');
            meta.textContent = loc.timezone || '';
            btn.appendChild(meta);
            btn.addEventListener('click', function () {
              keepLocationInput.value = 'no';
              manualFlagInput.value = '';
              manualConfirmedInput.value = '';
              locationIdInput.value = loc.id;
              showSelectedCity(title, loc.timezone || '');
            });
            placeResults.appendChild(btn);
          });
        })
        .catch(function () {
          placeResults.replaceChildren();
        });
    }, 200);
  });

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    showError('');

    if (!nameInput.value.trim()) {
      showError('Informe o nome de preferência.');
      nameInput.focus();
      return;
    }
    if (!birthDateInput.value) {
      showError('Informe a data de nascimento.');
      birthDateInput.focus();
      return;
    }
    if (certaintyInput.value !== 'unknown' && !birthTimeInput.value) {
      showError('Informe a hora de nascimento.');
      birthTimeInput.focus();
      return;
    }
    if (certaintyInput.value === 'approximate' && !endTimeInput.value) {
      showError('Informe o horário de fim da faixa aproximada.');
      endTimeInput.focus();
      return;
    }
    if (
      keepLocationInput.value !== 'yes' &&
      manualFlagInput.value !== 'yes' &&
      !locationIdInput.value
    ) {
      showError('Selecione uma cidade na lista, mantenha a cidade atual ou informe o local manualmente.');
      return;
    }

    syncHistoricalHidden();

    var originalLabel = submitBtn.textContent;
    submitBtn.disabled = true;
    submitBtn.textContent = 'Salvando...';

    fetch(form.action, {
      method: 'POST',
      body: new FormData(form),
      credentials: 'same-origin',
      headers: {
        'X-Requested-With': 'XMLHttpRequest',
        Accept: 'application/json'
      }
    })
      .then(function (res) {
        return res.json().then(function (body) {
          return { ok: res.ok, body: body };
        });
      })
      .then(function (result) {
        if (!result.ok) {
          throw new Error(
            (result.body && result.body.error) || 'Não foi possível salvar as alterações.'
          );
        }
        window.location.href = (result.body && result.body.redirect) || window.location.pathname;
      })
      .catch(function (err) {
        submitBtn.disabled = false;
        submitBtn.textContent = originalLabel;
        showError(err && err.message ? err.message : 'Erro ao salvar alterações.');
      });
  });

  // Delegação global: qualquer botão com data-edit-birth-chart abre o drawer.
  document.addEventListener('click', function (event) {
    var trigger = event.target.closest('[data-edit-birth-chart]');
    if (!trigger) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    var chartId = trigger.getAttribute('data-edit-birth-chart');
    if (chartId) {
      // Fecha dropdown do chart_switcher se aberto antes de abrir o drawer.
      var switcherPanel = document.getElementById('switcher-panel');
      var switcherTrigger = document.getElementById('switcher-trigger');
      if (switcherPanel && !switcherPanel.hidden && switcherTrigger) {
        switcherTrigger.click();
      }
      openDrawer(chartId, trigger);
    }
  });

  // Permite dispensar o banner de feedback após recálculo.
  document.addEventListener('click', function (event) {
    var dismiss = event.target.closest('[data-dismiss-birth-feedback]');
    if (!dismiss) {
      return;
    }
    var banner = dismiss.closest('.birth-edit-feedback');
    if (banner) {
      banner.remove();
    }
  });

  window.AstroBirthEditDrawer = {
    open: openDrawer,
    close: closeDrawer
  };
})();
