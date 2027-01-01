/* Seletor pesquisável de DDI internacional para campos de WhatsApp */

(function () {
  var COUNTRIES = [
    { iso: 'BR', name: 'Brasil', ddi: '55', flag: '🇧🇷', placeholder: '(11) 98765-4321' },
    { iso: 'PT', name: 'Portugal', ddi: '351', flag: '🇵🇹', placeholder: '912 345 678' },
    { iso: 'US', name: 'Estados Unidos', ddi: '1', flag: '🇺🇸', placeholder: '(415) 555-0199' },
    { iso: 'CA', name: 'Canadá', ddi: '1', flag: '🇨🇦', placeholder: '(416) 555-0199' },
    { iso: 'BE', name: 'Bélgica', ddi: '32', flag: '🇧🇪', placeholder: '470 12 34 56' },
    { iso: 'ES', name: 'Espanha', ddi: '34', flag: '🇪🇸', placeholder: '612 34 56 78' },
    { iso: 'FR', name: 'França', ddi: '33', flag: '🇫🇷', placeholder: '6 12 34 56 78' },
    { iso: 'IT', name: 'Itália', ddi: '39', flag: '🇮🇹', placeholder: '312 345 6789' },
    { iso: 'DE', name: 'Alemanha', ddi: '49', flag: '🇩🇪', placeholder: '151 23456789' },
    { iso: 'GB', name: 'Reino Unido', ddi: '44', flag: '🇬🇧', placeholder: '7400 123456' },
    { iso: 'IE', name: 'Irlanda', ddi: '353', flag: '🇮🇪', placeholder: '85 123 4567' },
    { iso: 'CH', name: 'Suíça', ddi: '41', flag: '🇨🇭', placeholder: '79 123 45 67' },
    { iso: 'NL', name: 'Países Baixos (Holanda)', ddi: '31', flag: '🇳🇱', placeholder: '6 12345678' },
    { iso: 'LU', name: 'Luxemburgo', ddi: '352', flag: '🇱🇺', placeholder: '621 123 456' },
    { iso: 'AT', name: 'Áustria', ddi: '43', flag: '🇦🇹', placeholder: '664 123456' },
    { iso: 'AR', name: 'Argentina', ddi: '54', flag: '🇦🇷', placeholder: '9 11 1234-5678' },
    { iso: 'UY', name: 'Uruguai', ddi: '598', flag: '🇺🇾', placeholder: '94 123 456' },
    { iso: 'CL', name: 'Chile', ddi: '56', flag: '🇨🇱', placeholder: '9 1234 5678' },
    { iso: 'CO', name: 'Colômbia', ddi: '57', flag: '🇨🇴', placeholder: '300 1234567' },
    { iso: 'MX', name: 'México', ddi: '52', flag: '🇲🇽', placeholder: '55 1234 5678' },
    { iso: 'PE', name: 'Peru', ddi: '51', flag: '🇵🇪', placeholder: '912 345 678' },
    { iso: 'PY', name: 'Paraguai', ddi: '595', flag: '🇵🇾', placeholder: '981 123456' },
    { iso: 'BO', name: 'Bolívia', ddi: '591', flag: '🇧🇴', placeholder: '71234567' },
    { iso: 'EC', name: 'Equador', ddi: '593', flag: '🇪🇨', placeholder: '99 123 4567' },
    { iso: 'VE', name: 'Venezuela', ddi: '58', flag: '🇻🇪', placeholder: '412 1234567' },
    { iso: 'CR', name: 'Costa Rica', ddi: '506', flag: '🇨🇷', placeholder: '8312 3456' },
    { iso: 'PA', name: 'Panamá', ddi: '507', flag: '🇵🇦', placeholder: '6123 4567' },
    { iso: 'DO', name: 'República Dominicana', ddi: '1', flag: '🇩🇴', placeholder: '809 555 0199' },
    { iso: 'IL', name: 'Israel', ddi: '972', flag: '🇮🇱', placeholder: '50 123 4567' },
    { iso: 'AU', name: 'Austrália', ddi: '61', flag: '🇦🇺', placeholder: '412 345 678' },
    { iso: 'NZ', name: 'Nova Zelândia', ddi: '64', flag: '🇳🇿', placeholder: '21 123 4567' },
    { iso: 'JP', name: 'Japão', ddi: '81', flag: '🇯🇵', placeholder: '90 1234 5678' },
    { iso: 'KR', name: 'Coreia do Sul', ddi: '82', flag: '🇰🇷', placeholder: '10 1234 5678' },
    { iso: 'CN', name: 'China', ddi: '86', flag: '🇨🇳', placeholder: '138 0013 8000' },
    { iso: 'IN', name: 'Índia', ddi: '91', flag: '🇮🇳', placeholder: '98123 45678' },
    { iso: 'SG', name: 'Singapura', ddi: '65', flag: '🇸🇬', placeholder: '8123 4567' },
    { iso: 'AE', name: 'Emirados Árabes', ddi: '971', flag: '🇦🇪', placeholder: '50 123 4567' },
    { iso: 'ZA', name: 'África do Sul', ddi: '27', flag: '🇿🇦', placeholder: '82 123 4567' },
    { iso: 'AO', name: 'Angola', ddi: '244', flag: '🇦🇴', placeholder: '923 123 456' },
    { iso: 'MZ', name: 'Moçambique', ddi: '258', flag: '🇲🇿', placeholder: '82 123 4567' },
    { iso: 'CV', name: 'Cabo Verde', ddi: '238', flag: '🇨🇻', placeholder: '991 12 34' },
    { iso: 'SE', name: 'Suécia', ddi: '46', flag: '🇸🇪', placeholder: '70 123 45 67' },
    { iso: 'NO', name: 'Noruega', ddi: '47', flag: '🇳🇴', placeholder: '412 34 567' },
    { iso: 'DK', name: 'Dinamarca', ddi: '45', flag: '🇩🇰', placeholder: '20 12 34 56' },
    { iso: 'FI', name: 'Finlândia', ddi: '358', flag: '🇫🇮', placeholder: '41 2345678' },
    { iso: 'PL', name: 'Polônia', ddi: '48', flag: '🇵🇱', placeholder: '512 345 678' },
    { iso: 'CZ', name: 'República Tcheca', ddi: '420', flag: '🇨🇿', placeholder: '601 123 456' },
    { iso: 'HU', name: 'Hungria', ddi: '36', flag: '🇭🇺', placeholder: '20 123 4567' },
    { iso: 'GR', name: 'Grécia', ddi: '30', flag: '🇬🇷', placeholder: '691 234 5678' },
    { iso: 'RO', name: 'Romênia', ddi: '40', flag: '🇷🇴', placeholder: '712 345 678' },
    { iso: 'HR', name: 'Croácia', ddi: '385', flag: '🇭🇷', placeholder: '91 234 5678' },
    { iso: 'TR', name: 'Turquia', ddi: '90', flag: '🇹🇷', placeholder: '532 123 45 67' },
    { iso: 'RU', name: 'Rússia', ddi: '7', flag: '🇷🇺', placeholder: '912 345 67 89' },
    { iso: 'UA', name: 'Ucrânia', ddi: '380', flag: '🇺🇦', placeholder: '50 123 4567' },
    { iso: 'TH', name: 'Tailândia', ddi: '66', flag: '🇹🇭', placeholder: '81 234 5678' },
    { iso: 'ID', name: 'Indonésia', ddi: '62', flag: '🇮🇩', placeholder: '812 3456 789' },
    { iso: 'PH', name: 'Filipinas', ddi: '63', flag: '🇵🇭', placeholder: '917 123 4567' },
    { iso: 'MA', name: 'Marrocos', ddi: '212', flag: '🇲🇦', placeholder: '612 345678' },
    { iso: 'EG', name: 'Egito', ddi: '20', flag: '🇪🇬', placeholder: '100 123 4567' },
  ];

  // Ordena cópia por tamanho de DDI decrescente para detectar prefixos mais longos primeiro (ex.: +351 antes de +3)
  var COUNTRIES_BY_DDI_LEN = COUNTRIES.slice().sort(function (a, b) {
    return b.ddi.length - a.ddi.length;
  });

  function stripAccents(text) {
    return (text || '')
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '');
  }

  function findCountryByValue(rawValue) {
    var trimmed = (rawValue || '').trim();
    if (!trimmed) {
      return { country: COUNTRIES[0], local: '' };
    }
    if (trimmed.startsWith('+') || trimmed.startsWith('00')) {
      var normalized = trimmed.startsWith('00') ? trimmed.slice(2) : trimmed.slice(1);
      var digitsOnly = normalized.replace(/\D+/g, '');
      for (var i = 0; i < COUNTRIES_BY_DDI_LEN.length; i += 1) {
        var c = COUNTRIES_BY_DDI_LEN[i];
        if (digitsOnly.startsWith(c.ddi)) {
          var rest = normalized.replace(new RegExp('^\\s*' + c.ddi + '[\\s\\-]*'), '').trim();
          return { country: c, local: rest };
        }
      }
      return { country: COUNTRIES[0], local: trimmed };
    }
    return { country: COUNTRIES[0], local: trimmed };
  }

  function enhanceInput(hiddenInput) {
    if (!hiddenInput || hiddenInput._phoneDdiEnhanced) {
      return;
    }
    hiddenInput._phoneDdiEnhanced = true;

    var selectedCountry = COUNTRIES[0];

    var wrap = document.createElement('div');
    wrap.className = 'phone-ddi-wrap';

    var trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'phone-ddi-trigger';
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.setAttribute('aria-label', 'Selecionar código do país (DDI)');

    var flagSpan = document.createElement('span');
    flagSpan.className = 'phone-ddi-flag';
    flagSpan.setAttribute('aria-hidden', 'true');

    var codeSpan = document.createElement('span');
    codeSpan.className = 'phone-ddi-code';

    var caretSpan = document.createElement('span');
    caretSpan.className = 'phone-ddi-caret';
    caretSpan.setAttribute('aria-hidden', 'true');
    caretSpan.textContent = '▾';

    trigger.appendChild(flagSpan);
    trigger.appendChild(codeSpan);
    trigger.appendChild(caretSpan);

    var localInput = document.createElement('input');
    localInput.type = 'tel';
    localInput.className = 'phone-ddi-local';
    localInput.setAttribute('autocomplete', 'tel-national');
    if (hiddenInput.getAttribute('aria-label')) {
      localInput.setAttribute('aria-label', hiddenInput.getAttribute('aria-label'));
    }

    var popover = document.createElement('div');
    popover.className = 'phone-ddi-popover';
    popover.hidden = true;

    var searchWrap = document.createElement('div');
    searchWrap.className = 'phone-ddi-search-wrap';

    var searchInput = document.createElement('input');
    searchInput.type = 'search';
    searchInput.className = 'phone-ddi-search';
    searchInput.placeholder = 'Buscar país ou DDI (ex.: 32, Bélgica)...';
    searchInput.setAttribute('aria-label', 'Filtrar país ou código DDI');
    searchWrap.appendChild(searchInput);

    var list = document.createElement('ul');
    list.className = 'phone-ddi-list';
    list.setAttribute('role', 'listbox');

    popover.appendChild(searchWrap);
    popover.appendChild(list);

    wrap.appendChild(trigger);
    wrap.appendChild(localInput);
    wrap.appendChild(popover);

    // Esconde o input original (que continua participando do form e de JS externos)
    hiddenInput.type = 'hidden';
    hiddenInput.parentNode.insertBefore(wrap, hiddenInput.nextSibling);

    function renderTrigger() {
      flagSpan.textContent = selectedCountry.flag;
      codeSpan.textContent = '+' + selectedCountry.ddi;
      localInput.placeholder = selectedCountry.placeholder || 'Número de WhatsApp';
    }

    function syncHiddenValue() {
      var localVal = (localInput.value || '').trim();
      if (!localVal) {
        hiddenInput.value = '';
        return;
      }
      if (localVal.startsWith('+') || localVal.startsWith('00')) {
        var detected = findCountryByValue(localVal);
        if (detected.country && detected.local !== localVal) {
          selectedCountry = detected.country;
          localInput.value = detected.local;
          renderTrigger();
          hiddenInput.value = '+' + selectedCountry.ddi + ' ' + detected.local;
          return;
        }
        hiddenInput.value = localVal;
        return;
      }
      hiddenInput.value = '+' + selectedCountry.ddi + ' ' + localVal;
    }

    function syncFromHidden() {
      var parsed = findCountryByValue(hiddenInput.value);
      selectedCountry = parsed.country;
      localInput.value = parsed.local;
      renderTrigger();
    }

    function renderOptions(query) {
      var rawQuery = (query || '').trim();
      var qText = stripAccents(rawQuery);
      var qDigits = rawQuery.replace(/\D+/g, '');

      var filtered = COUNTRIES.filter(function (country) {
        if (!rawQuery) {
          return true;
        }
        var matchCode = qDigits && country.ddi.indexOf(qDigits) === 0;
        var matchName = qText && stripAccents(country.name).indexOf(qText) !== -1;
        var matchIso = qText && country.iso.toLowerCase() === qText;
        return Boolean(matchCode || matchName || matchIso);
      });

      // Quando o usuário digita exatamente um DDI (ex.: "32"), coloca match exato no topo
      if (qDigits) {
        filtered.sort(function (a, b) {
          var aExact = a.ddi === qDigits ? 0 : 1;
          var bExact = b.ddi === qDigits ? 0 : 1;
          return aExact - bExact;
        });
      }

      list.innerHTML = '';
      if (!filtered.length) {
        var empty = document.createElement('li');
        empty.className = 'phone-ddi-empty';
        empty.textContent = 'Nenhum país encontrado.';
        list.appendChild(empty);
        return;
      }

      filtered.forEach(function (country) {
        var li = document.createElement('li');
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'phone-ddi-option';
        if (country.iso === selectedCountry.iso && country.ddi === selectedCountry.ddi) {
          btn.classList.add('is-selected');
        }
        btn.setAttribute('role', 'option');
        btn.innerHTML =
          '<span class="phone-ddi-option-left">' +
          '<span class="phone-ddi-flag" aria-hidden="true">' + country.flag + '</span>' +
          '<span class="phone-ddi-option-name">' + country.name + '</span>' +
          '</span>' +
          '<span class="phone-ddi-option-code">+' + country.ddi + '</span>';
        btn.addEventListener('click', function () {
          selectedCountry = country;
          renderTrigger();
          syncHiddenValue();
          closePopover();
          localInput.focus();
        });
        li.appendChild(btn);
        list.appendChild(li);
      });
    }

    function openPopover() {
      popover.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      searchInput.value = '';
      renderOptions('');
      searchInput.focus();
    }

    function closePopover() {
      popover.hidden = true;
      trigger.setAttribute('aria-expanded', 'false');
    }

    trigger.addEventListener('click', function (event) {
      event.preventDefault();
      if (popover.hidden) {
        openPopover();
      } else {
        closePopover();
      }
    });

    searchInput.addEventListener('input', function () {
      renderOptions(searchInput.value);
    });

    searchInput.addEventListener('keydown', function (event) {
      if (event.key === 'Enter') {
        event.preventDefault();
        var firstOption = list.querySelector('.phone-ddi-option');
        if (firstOption) {
          firstOption.click();
        }
      } else if (event.key === 'Escape') {
        event.preventDefault();
        closePopover();
        trigger.focus();
      }
    });

    localInput.addEventListener('input', syncHiddenValue);
    localInput.addEventListener('blur', syncHiddenValue);

    document.addEventListener('click', function (event) {
      if (!popover.hidden && !wrap.contains(event.target)) {
        closePopover();
      }
    });

    hiddenInput._syncPhoneDdi = syncFromHidden;
    syncFromHidden();
  }

  function initAll() {
    document.querySelectorAll('input[data-phone-ddi]').forEach(enhanceInput);
  }

  window.syncPhoneDdiInput = function (inputEl) {
    if (!inputEl) {
      return;
    }
    if (!inputEl._phoneDdiEnhanced) {
      enhanceInput(inputEl);
    }
    if (typeof inputEl._syncPhoneDdi === 'function') {
      inputEl._syncPhoneDdi();
    }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initAll);
  } else {
    initAll();
  }
})();
