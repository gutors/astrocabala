/* Ditado por voz (Gemini) e notas de áudio gravadas do astrólogo. */
(function () {
  'use strict';

  var MAX_DURATION_SECONDS = 300; // 5 minutos
  var activeRecorder = null;
  var savedAudiosStore = null;

  var ICON_MIC =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<rect x="9" y="2" width="6" height="12" rx="3"></rect>' +
    '<path d="M5 10a7 7 0 0 0 14 0"></path>' +
    '<line x1="12" y1="19" x2="12" y2="22"></line>' +
    '<line x1="8" y1="22" x2="16" y2="22"></line>' +
    '</svg>';

  var ICON_RECORD =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<circle cx="12" cy="12" r="9"></circle>' +
    '<circle cx="12" cy="12" r="3.5" fill="currentColor"></circle>' +
    '</svg>';

  var ICON_STOP =
    '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">' +
    '<rect x="6" y="6" width="12" height="12" rx="2"></rect>' +
    '</svg>';

  var ICON_WAVE =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M3 12h2"></path>' +
    '<path d="M7 8v8"></path>' +
    '<path d="M11 4v16"></path>' +
    '<path d="M15 8v8"></path>' +
    '<path d="M19 10v4"></path>' +
    '</svg>';

  function formatDuration(totalSeconds) {
    var safe = Math.max(0, Math.floor(Number(totalSeconds) || 0));
    var mins = Math.floor(safe / 60);
    var secs = safe % 60;
    return String(mins).padStart(2, '0') + ':' + String(secs).padStart(2, '0');
  }

  function loadInitialAudios() {
    if (savedAudiosStore !== null) {
      return savedAudiosStore;
    }
    savedAudiosStore = {};
    var el = document.getElementById('va-initial-audios');
    if (el) {
      try {
        var parsed = JSON.parse(el.textContent || '{}');
        if (parsed && typeof parsed === 'object') {
          savedAudiosStore = parsed;
        }
      } catch (_err) {
        savedAudiosStore = {};
      }
    }
    return savedAudiosStore;
  }

  function getSavedAudio(fieldKey) {
    var map = loadInitialAudios();
    return map[fieldKey] || null;
  }

  function setSavedAudio(fieldKey, audioData) {
    var map = loadInitialAudios();
    if (audioData) {
      map[fieldKey] = audioData;
    } else {
      delete map[fieldKey];
    }
  }

  function resolveCsrfToken() {
    var scriptEl = document.getElementById('voice-audio-script');
    if (scriptEl && scriptEl.dataset.csrf) {
      return scriptEl.dataset.csrf;
    }
    var meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && meta.content) {
      return meta.content;
    }
    var input = document.querySelector('input[name="csrf"]');
    if (input && input.value) {
      return input.value;
    }
    var bootstrap = document.getElementById('relocated-transits-bootstrap');
    if (bootstrap) {
      try {
        var parsed = JSON.parse(bootstrap.textContent || '{}');
        if (parsed && parsed.csrf) {
          return parsed.csrf;
        }
      } catch (_err) {
        // Ignora JSON inválido
      }
    }
    return '';
  }

  function resolveChartId(textarea) {
    if (textarea && textarea.dataset.vaChartId) {
      return textarea.dataset.vaChartId;
    }
    var scriptEl = document.getElementById('voice-audio-script');
    if (scriptEl && scriptEl.dataset.chartId) {
      return scriptEl.dataset.chartId;
    }
    return '';
  }

  function pickRecorderMimeType() {
    if (typeof window.MediaRecorder === 'undefined') {
      return '';
    }
    var candidates = [
      'audio/webm;codecs=opus',
      'audio/webm',
      'audio/mp4',
      'audio/ogg;codecs=opus',
      'audio/ogg',
    ];
    for (var i = 0; i < candidates.length; i += 1) {
      if (
        typeof window.MediaRecorder.isTypeSupported === 'function' &&
        window.MediaRecorder.isTypeSupported(candidates[i])
      ) {
        return candidates[i];
      }
    }
    return '';
  }

  function extensionForMime(mimeType) {
    var base = String(mimeType || '').split(';')[0].trim().toLowerCase();
    if (base === 'audio/mp4' || base === 'audio/m4a' || base === 'audio/x-m4a') {
      return 'm4a';
    }
    if (base === 'audio/ogg') {
      return 'ogg';
    }
    if (base === 'audio/mpeg' || base === 'audio/mp3') {
      return 'mp3';
    }
    if (base === 'audio/wav' || base === 'audio/x-wav') {
      return 'wav';
    }
    return 'webm';
  }

  function appendTranscript(textarea, text) {
    var cleaned = String(text || '').trim();
    if (!cleaned) {
      return;
    }
    var current = textarea.value || '';
    if (current.trim().length > 0) {
      var sep = current.endsWith('\n') ? '' : '\n';
      textarea.value = current + sep + cleaned;
    } else {
      textarea.value = cleaned;
    }
    textarea.dispatchEvent(new Event('input', { bubbles: true }));
    textarea.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function inferContextHint(textarea) {
    if (textarea.dataset.vaContext) {
      return textarea.dataset.vaContext;
    }
    if (textarea.getAttribute('aria-label')) {
      return textarea.getAttribute('aria-label');
    }
    if (textarea.id) {
      var explicitLabel = document.querySelector('label[for="' + CSS.escape(textarea.id) + '"]');
      if (explicitLabel) {
        return (explicitLabel.textContent || '').trim().slice(0, 100);
      }
    }
    var parentLabel = textarea.closest('label');
    if (parentLabel) {
      var clone = parentLabel.cloneNode(true);
      clone.querySelectorAll('textarea, .va-bar, .textarea-wrap').forEach(function (el) {
        el.remove();
      });
      var labelText = (clone.textContent || '').trim();
      if (labelText) {
        return labelText.slice(0, 100);
      }
    }
    return '';
  }

  function startMediaCapture(options) {
    var onTick = options.onTick || function () {};
    var onComplete = options.onComplete || function () {};
    var onCancel = options.onCancel || function () {};
    var onError = options.onError || function () {};

    if (
      !navigator.mediaDevices ||
      typeof navigator.mediaDevices.getUserMedia !== 'function' ||
      typeof window.MediaRecorder === 'undefined'
    ) {
      onError('Seu navegador não suporta gravação de áudio neste ambiente.');
      return null;
    }

    if (activeRecorder) {
      onError('Finalize ou cancele a gravação em andamento antes de iniciar outra.');
      return null;
    }

    var state = {
      stream: null,
      recorder: null,
      chunks: [],
      timerId: null,
      startedAt: 0,
      elapsedSeconds: 0,
      cancelled: false,
      stopped: false,
    };

    function cleanup() {
      if (state.timerId) {
        clearInterval(state.timerId);
        state.timerId = null;
      }
      if (state.stream) {
        state.stream.getTracks().forEach(function (track) {
          track.stop();
        });
        state.stream = null;
      }
      if (activeRecorder === controller) {
        activeRecorder = null;
      }
    }

    var controller = {
      stop: function () {
        if (state.stopped) {
          return;
        }
        state.stopped = true;
        if (state.recorder && state.recorder.state !== 'inactive') {
          state.recorder.stop();
        } else {
          cleanup();
        }
      },
      cancel: function () {
        state.cancelled = true;
        if (state.stopped) {
          return;
        }
        state.stopped = true;
        if (state.recorder && state.recorder.state !== 'inactive') {
          state.recorder.stop();
        } else {
          cleanup();
          onCancel();
        }
      },
    };

    activeRecorder = controller;

    navigator.mediaDevices
      .getUserMedia({ audio: true })
      .then(function (stream) {
        if (state.cancelled) {
          stream.getTracks().forEach(function (t) {
            t.stop();
          });
          cleanup();
          onCancel();
          return;
        }
        state.stream = stream;
        var mimeType = pickRecorderMimeType();
        var recorderOptions = mimeType ? { mimeType: mimeType } : undefined;
        var recorder = new window.MediaRecorder(stream, recorderOptions);
        state.recorder = recorder;
        state.startedAt = Date.now();
        state.elapsedSeconds = 0;

        recorder.addEventListener('dataavailable', function (event) {
          if (event.data && event.data.size > 0) {
            state.chunks.push(event.data);
          }
        });

        recorder.addEventListener('stop', function () {
          var elapsed = Math.min(
            MAX_DURATION_SECONDS,
            Math.max(1, Math.round((Date.now() - state.startedAt) / 1000))
          );
          var actualMime =
            recorder.mimeType ||
            mimeType ||
            (state.chunks[0] && state.chunks[0].type) ||
            'audio/webm';
          var blob = new Blob(state.chunks, { type: actualMime });
          var wasCancelled = state.cancelled;
          cleanup();
          if (wasCancelled) {
            onCancel();
            return;
          }
          if (!blob.size) {
            onError('Nenhum som foi capturado. Tente novamente.');
            return;
          }
          onComplete(blob, elapsed, actualMime);
        });

        recorder.addEventListener('error', function () {
          cleanup();
          onError('Erro ao gravar áudio no dispositivo.');
        });

        recorder.start(250);
        onTick(0);

        state.timerId = setInterval(function () {
          var elapsed = Math.floor((Date.now() - state.startedAt) / 1000);
          state.elapsedSeconds = elapsed;
          onTick(Math.min(elapsed, MAX_DURATION_SECONDS));
          if (elapsed >= MAX_DURATION_SECONDS) {
            controller.stop();
          }
        }, 250);
      })
      .catch(function (err) {
        cleanup();
        if (err && (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError')) {
          onError('Permissão do microfone negada. Libere o acesso no navegador e tente novamente.');
        } else if (err && err.name === 'NotFoundError') {
          onError('Nenhum microfone foi encontrado neste dispositivo.');
        } else {
          onError('Não foi possível acessar o microfone.');
        }
      });

    return controller;
  }

  function parseJsonResponse(response, fallbackError) {
    return response
      .json()
      .catch(function () {
        return {};
      })
      .then(function (data) {
        if (!response.ok) {
          var message = (data && data.error) || fallbackError;
          throw new Error(message);
        }
        return data;
      });
  }

  function uploadForTranscription(blob, durationSeconds, mimeType, contextHint) {
    var formData = new FormData();
    var ext = extensionForMime(mimeType);
    formData.append('audio', blob, 'ditado.' + ext);
    formData.append('duration_seconds', String(durationSeconds));
    formData.append('csrf', resolveCsrfToken());
    if (contextHint) {
      formData.append('context_hint', contextHint);
    }

    return fetch('/api/audio/transcribe', {
      method: 'POST',
      body: formData,
      credentials: 'same-origin',
    }).then(function (response) {
      return parseJsonResponse(
        response,
        'Não foi possível transcrever o áudio agora. Tente novamente.'
      );
    });
  }

  function uploadSavedAudio(chartId, scope, fieldKey, blob, durationSeconds, mimeType) {
    var formData = new FormData();
    var ext = extensionForMime(mimeType);
    formData.append('audio', blob, 'nota.' + ext);
    formData.append('scope', scope);
    formData.append('field_key', fieldKey);
    formData.append('duration_seconds', String(durationSeconds));
    formData.append('csrf', resolveCsrfToken());

    return fetch('/api/mapas/' + encodeURIComponent(chartId) + '/audios', {
      method: 'POST',
      body: formData,
      credentials: 'same-origin',
    }).then(function (response) {
      return parseJsonResponse(
        response,
        'Não foi possível salvar o áudio agora. Tente novamente.'
      );
    });
  }

  function deleteSavedAudio(deleteUrl) {
    var formData = new FormData();
    formData.append('csrf', resolveCsrfToken());
    return fetch(deleteUrl, {
      method: 'POST',
      body: formData,
      credentials: 'same-origin',
    }).then(function (response) {
      return parseJsonResponse(
        response,
        'Não foi possível excluir o áudio agora.'
      );
    });
  }

  function transcribeSavedAudio(transcribeUrl, contextHint) {
    var formData = new FormData();
    formData.append('csrf', resolveCsrfToken());
    if (contextHint) {
      formData.append('context_hint', contextHint);
    }
    return fetch(transcribeUrl, {
      method: 'POST',
      body: formData,
      credentials: 'same-origin',
    }).then(function (response) {
      return parseJsonResponse(
        response,
        'Não foi possível transcrever o áudio salvo agora.'
      );
    });
  }

  function createVoiceWidget(textarea) {
    var audioScope = textarea.dataset.vaAudioScope || '';
    var audioKey = textarea.dataset.vaAudioKey || '';
    var chartId = resolveChartId(textarea);
    var supportsSavedAudio = Boolean(audioScope && audioKey && chartId);

    var bar = document.createElement('div');
    bar.className = 'va-bar';
    bar.dataset.vaDictationBar = 'yes';
    if (supportsSavedAudio) {
      bar.dataset.vaAudioScope = audioScope;
      bar.dataset.vaAudioKey = audioKey;
    }
    bar.addEventListener('click', function (event) {
      event.stopPropagation();
    });

    // mode: idle | recording_dictate | processing_dictate | recording_audio | uploading_audio | transcribing_saved | deleting_audio
    var mode = 'idle';
    var confirmDelete = false;
    var errorMessage = '';
    var timerSeconds = 0;
    var recorderCtrl = null;
    var timerEl = null;
    var savedAudio = supportsSavedAudio ? getSavedAudio(audioKey) : null;

    function render() {
      bar.replaceChildren();
      timerEl = null;

      if (mode === 'recording_dictate' || mode === 'recording_audio') {
        var pill = document.createElement('span');
        pill.className = 'va-recording-pill';
        pill.innerHTML = '<span class="va-rec-dot" aria-hidden="true"></span>';
        timerEl = document.createElement('span');
        timerEl.textContent =
          formatDuration(timerSeconds) + ' / ' + formatDuration(MAX_DURATION_SECONDS);
        pill.appendChild(timerEl);

        var stopBtn = document.createElement('button');
        stopBtn.type = 'button';
        stopBtn.className = 'va-btn va-btn-stop';
        stopBtn.innerHTML =
          ICON_STOP +
          '<span>' +
          (mode === 'recording_audio' ? 'Parar e salvar' : 'Parar') +
          '</span>';
        stopBtn.addEventListener('click', function (event) {
          event.preventDefault();
          event.stopPropagation();
          if (recorderCtrl) {
            recorderCtrl.stop();
          }
        });

        var cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'va-btn va-btn-cancel';
        cancelBtn.textContent = 'Cancelar';
        cancelBtn.addEventListener('click', function (event) {
          event.preventDefault();
          event.stopPropagation();
          if (recorderCtrl) {
            recorderCtrl.cancel();
          }
        });

        bar.appendChild(pill);
        bar.appendChild(stopBtn);
        bar.appendChild(cancelBtn);
      } else if (
        mode === 'processing_dictate' ||
        mode === 'uploading_audio' ||
        mode === 'transcribing_saved' ||
        mode === 'deleting_audio'
      ) {
        var status = document.createElement('span');
        status.className = 'va-status';
        status.setAttribute('role', 'status');
        status.setAttribute('aria-live', 'polite');
        var label = 'Processando...';
        if (mode === 'processing_dictate' || mode === 'transcribing_saved') {
          label = 'Transcrevendo áudio...';
        } else if (mode === 'uploading_audio') {
          label = 'Salvando áudio...';
        } else if (mode === 'deleting_audio') {
          label = 'Excluindo áudio...';
        }
        status.innerHTML =
          '<span class="va-spinner" aria-hidden="true"></span><span>' + label + '</span>';
        bar.appendChild(status);
      } else {
        var dictateBtn = document.createElement('button');
        dictateBtn.type = 'button';
        dictateBtn.className = 'va-btn va-btn-dictate';
        dictateBtn.innerHTML = ICON_MIC + '<span>Ditar</span>';
        dictateBtn.title = 'Ditar texto em português usando IA (acrescenta ao final do campo)';
        dictateBtn.addEventListener('click', function (event) {
          event.preventDefault();
          event.stopPropagation();
          startDictation();
        });
        bar.appendChild(dictateBtn);

        if (supportsSavedAudio && !savedAudio) {
          var recordBtn = document.createElement('button');
          recordBtn.type = 'button';
          recordBtn.className = 'va-btn va-btn-record';
          recordBtn.innerHTML = ICON_RECORD + '<span>Gravar áudio</span>';
          recordBtn.title = 'Gravar áudio de até 5 minutos para o cliente ouvir na página web';
          recordBtn.addEventListener('click', function (event) {
            event.preventDefault();
            event.stopPropagation();
            startAudioRecording();
          });
          bar.appendChild(recordBtn);
        }
      }

      if (supportsSavedAudio && savedAudio && mode === 'idle') {
        var card = document.createElement('div');
        card.className = 'va-audio-card';
        card.dataset.vaSavedAudioId = String(savedAudio.id);

        var head = document.createElement('div');
        head.className = 'va-audio-head';
        var title = document.createElement('span');
        title.className = 'va-audio-title';
        title.innerHTML = ICON_WAVE + '<span>Áudio salvo para o cliente</span>';
        var durBadge = document.createElement('span');
        durBadge.className = 'va-audio-duration';
        durBadge.textContent = formatDuration(savedAudio.duration_seconds || 0);
        head.appendChild(title);
        head.appendChild(durBadge);
        card.appendChild(head);

        var player = document.createElement('audio');
        player.className = 'va-audio-player';
        player.controls = true;
        player.preload = 'metadata';
        player.src = savedAudio.stream_url + '?v=' + encodeURIComponent(String(savedAudio.id)) + '_' + Date.now();
        card.appendChild(player);

        var actions = document.createElement('div');
        actions.className = 'va-audio-actions';

        var reRecordBtn = document.createElement('button');
        reRecordBtn.type = 'button';
        reRecordBtn.className = 'va-btn va-btn-record';
        reRecordBtn.textContent = 'Regravar';
        reRecordBtn.addEventListener('click', function (event) {
          event.preventDefault();
          event.stopPropagation();
          confirmDelete = false;
          startAudioRecording();
        });

        var transcribeBtn = document.createElement('button');
        transcribeBtn.type = 'button';
        transcribeBtn.className = 'va-btn va-btn-dictate';
        transcribeBtn.textContent = 'Transcrever';
        transcribeBtn.title = 'Transcrever este áudio salvo e acrescentar o texto ao campo';
        transcribeBtn.addEventListener('click', function (event) {
          event.preventDefault();
          event.stopPropagation();
          confirmDelete = false;
          runTranscribeSaved();
        });

        var deleteBtn = document.createElement('button');
        deleteBtn.type = 'button';
        deleteBtn.className = 'va-btn va-btn-danger';
        deleteBtn.textContent = 'Excluir';
        deleteBtn.addEventListener('click', function (event) {
          event.preventDefault();
          event.stopPropagation();
          confirmDelete = true;
          errorMessage = '';
          render();
        });

        actions.appendChild(reRecordBtn);
        actions.appendChild(transcribeBtn);
        actions.appendChild(deleteBtn);
        card.appendChild(actions);

        if (confirmDelete) {
          var confirmRow = document.createElement('div');
          confirmRow.className = 'va-confirm-row';
          var confirmMsg = document.createElement('span');
          confirmMsg.textContent = 'Excluir este áudio gravado?';

          var confirmYes = document.createElement('button');
          confirmYes.type = 'button';
          confirmYes.className = 'va-btn va-btn-stop';
          confirmYes.textContent = 'Confirmar exclusão';
          confirmYes.addEventListener('click', function (event) {
            event.preventDefault();
            event.stopPropagation();
            runDeleteSaved();
          });

          var confirmNo = document.createElement('button');
          confirmNo.type = 'button';
          confirmNo.className = 'va-btn va-btn-cancel';
          confirmNo.textContent = 'Cancelar';
          confirmNo.addEventListener('click', function (event) {
            event.preventDefault();
            event.stopPropagation();
            confirmDelete = false;
            render();
          });

          confirmRow.appendChild(confirmMsg);
          confirmRow.appendChild(confirmYes);
          confirmRow.appendChild(confirmNo);
          card.appendChild(confirmRow);
        }

        bar.appendChild(card);
      }

      if (errorMessage) {
        var errEl = document.createElement('div');
        errEl.className = 'va-error';
        errEl.setAttribute('role', 'alert');
        errEl.textContent = errorMessage;
        bar.appendChild(errEl);
      }
    }

    function startDictation() {
      errorMessage = '';
      confirmDelete = false;
      timerSeconds = 0;
      mode = 'recording_dictate';
      render();

      recorderCtrl = startMediaCapture({
        onTick: function (elapsed) {
          timerSeconds = elapsed;
          if (timerEl) {
            timerEl.textContent =
              formatDuration(elapsed) + ' / ' + formatDuration(MAX_DURATION_SECONDS);
          }
        },
        onCancel: function () {
          recorderCtrl = null;
          mode = 'idle';
          errorMessage = '';
          render();
        },
        onError: function (msg) {
          recorderCtrl = null;
          mode = 'idle';
          errorMessage = msg;
          render();
        },
        onComplete: function (blob, elapsed, mimeType) {
          recorderCtrl = null;
          mode = 'processing_dictate';
          errorMessage = '';
          render();

          uploadForTranscription(blob, elapsed, mimeType, inferContextHint(textarea))
            .then(function (data) {
              mode = 'idle';
              if (data && data.text) {
                appendTranscript(textarea, data.text);
              }
              render();
            })
            .catch(function (err) {
              mode = 'idle';
              errorMessage =
                (err && err.message) ||
                'Erro ao transcrever o áudio. Seu texto foi preservado.';
              render();
            });
        },
      });
    }

    function startAudioRecording() {
      errorMessage = '';
      confirmDelete = false;
      timerSeconds = 0;
      mode = 'recording_audio';
      render();

      recorderCtrl = startMediaCapture({
        onTick: function (elapsed) {
          timerSeconds = elapsed;
          if (timerEl) {
            timerEl.textContent =
              formatDuration(elapsed) + ' / ' + formatDuration(MAX_DURATION_SECONDS);
          }
        },
        onCancel: function () {
          recorderCtrl = null;
          mode = 'idle';
          errorMessage = '';
          render();
        },
        onError: function (msg) {
          recorderCtrl = null;
          mode = 'idle';
          errorMessage = msg;
          render();
        },
        onComplete: function (blob, elapsed, mimeType) {
          recorderCtrl = null;
          mode = 'uploading_audio';
          errorMessage = '';
          render();

          uploadSavedAudio(chartId, audioScope, audioKey, blob, elapsed, mimeType)
            .then(function (data) {
              savedAudio = data;
              setSavedAudio(audioKey, data);
              mode = 'idle';
              render();
            })
            .catch(function (err) {
              mode = 'idle';
              errorMessage =
                (err && err.message) ||
                'Erro ao salvar o áudio. Tente novamente.';
              render();
            });
        },
      });
    }

    function runTranscribeSaved() {
      if (!savedAudio || !savedAudio.transcribe_url) {
        return;
      }
      errorMessage = '';
      mode = 'transcribing_saved';
      render();

      transcribeSavedAudio(savedAudio.transcribe_url, inferContextHint(textarea))
        .then(function (data) {
          mode = 'idle';
          if (data && data.text) {
            appendTranscript(textarea, data.text);
          }
          render();
        })
        .catch(function (err) {
          mode = 'idle';
          errorMessage =
            (err && err.message) ||
            'Erro ao transcrever o áudio salvo. Seu texto foi preservado.';
          render();
        });
    }

    function runDeleteSaved() {
      if (!savedAudio || !savedAudio.delete_url) {
        return;
      }
      errorMessage = '';
      confirmDelete = false;
      mode = 'deleting_audio';
      render();

      deleteSavedAudio(savedAudio.delete_url)
        .then(function () {
          savedAudio = null;
          setSavedAudio(audioKey, null);
          mode = 'idle';
          render();
        })
        .catch(function (err) {
          mode = 'idle';
          errorMessage =
            (err && err.message) ||
            'Não foi possível excluir o áudio.';
          render();
        });
    }

    render();
    return bar;
  }

  function enhanceTextarea(textarea) {
    if (!textarea || textarea.dataset.vaEnhanced === 'yes') {
      return;
    }
    if (textarea.dataset.vaDisable === 'yes' || textarea.readOnly || textarea.disabled) {
      return;
    }
    textarea.dataset.vaEnhanced = 'yes';

    var bar = createVoiceWidget(textarea);
    var wrap = textarea.closest('.textarea-wrap');
    var anchor = wrap && wrap.contains(textarea) ? wrap : textarea;

    var enclosingLabel = anchor.parentElement && anchor.parentElement.tagName === 'LABEL'
      ? anchor.parentElement
      : null;
    if (enclosingLabel && enclosingLabel.parentElement) {
      enclosingLabel.insertAdjacentElement('afterend', bar);
    } else {
      anchor.insertAdjacentElement('afterend', bar);
    }
  }

  function enhance(root) {
    var scope = root || document;
    if (!scope || typeof scope.querySelectorAll !== 'function') {
      return;
    }
    scope.querySelectorAll('textarea').forEach(enhanceTextarea);
  }

  function initObserver() {
    if (typeof window.MutationObserver === 'undefined' || !document.body) {
      return;
    }
    var scheduled = false;
    var observer = new window.MutationObserver(function (mutations) {
      var hasAdded = false;
      for (var i = 0; i < mutations.length; i += 1) {
        if (mutations[i].addedNodes && mutations[i].addedNodes.length > 0) {
          hasAdded = true;
          break;
        }
      }
      if (!hasAdded || scheduled) {
        return;
      }
      scheduled = true;
      window.requestAnimationFrame(function () {
        scheduled = false;
        enhance(document);
      });
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  window.PortalVoiceAudio = {
    enhance: enhance,
    appendTranscript: appendTranscript,
    formatDuration: formatDuration,
    resolveCsrfToken: resolveCsrfToken,
    startMediaCapture: startMediaCapture,
    extensionForMime: extensionForMime,
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () {
      enhance(document);
      initObserver();
    });
  } else {
    enhance(document);
    initObserver();
  }
})();
