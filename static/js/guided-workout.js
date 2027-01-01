// Treino guiado: botões de mais e menos, relógio do descanso e bip.
(() => {
  const KEY = 'rest-end';
  let end = Number(sessionStorage.getItem(KEY));
  let timer = null;
  let audio = null;
  let wakeLock = null;
  let sent = null;

  const find = (selector) => document.querySelector(selector);

  // O navegador só libera o som depois de um toque na tela.
  const unlockAudio = () => {
    if (!window.AudioContext) return;
    audio ??= new AudioContext();
    if (audio.state !== 'running') audio.resume().catch(() => {});
  };

  const beep = () => {
    navigator.vibrate?.([200, 100, 200]);
    if (!audio) return;
    [0, 0.3].forEach((delay) => {
      const start = audio.currentTime + delay;
      const tone = audio.createOscillator();
      const volume = audio.createGain();
      tone.frequency.value = 880;
      volume.gain.setValueAtTime(0.4, start);
      volume.gain.setTargetAtTime(0, start + 0.15, 0.02);
      tone.connect(volume).connect(audio.destination);
      tone.start(start);
      tone.stop(start + 0.25);
    });
  };

  // Alguns celulares não aceitam manter a tela acesa: o treino segue igual.
  const keepAwake = async () => {
    if (!find('[data-guided]')) {
      wakeLock?.release();
      wakeLock = null;
    } else if (document.visibilityState === 'visible' && (!wakeLock || wakeLock.released)) {
      try {
        wakeLock = await navigator.wakeLock?.request('screen');
      } catch {
        wakeLock = null;
      }
    }
  };

  const show = () => {
    const isResting = end > Date.now();
    const rest = find('[data-rest]');
    if (!rest) return;
    rest.hidden = !isResting;
    find('[data-rest-actions]').hidden = !isResting;
    find('[data-rest-hide]').hidden = isResting;
    if (isResting) {
      const seconds = Math.ceil((end - Date.now()) / 1000);
      find('[data-rest-clock]').textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
    }
  };

  const setEnd = (value) => {
    end = value;
    clearInterval(timer);
    if (end > Date.now()) {
      sessionStorage.setItem(KEY, end);
      timer = setInterval(tick, 250);
    } else {
      end = 0;
      sessionStorage.removeItem(KEY);
    }
    show();
  };

  const tick = () => {
    if (end > Date.now()) {
      show();
      return;
    }
    setEnd(0);
    beep();
    find('[data-guided] h1')?.focus({ preventScroll: true });
  };

  const step = (button) => {
    const input = button.parentElement.querySelector('input');
    const value = Number(input.value.replace(',', '.')) || 0;
    const next = Math.max(0, value + Number(button.dataset.stepBy) * Number(input.dataset.step));
    input.value = String(next).replace('.', input.type === 'number' ? '.' : ',');
  };

  document.addEventListener('click', (event) => {
    unlockAudio();
    const button = event.target.closest('button');
    if (!button) return;
    if (button.matches('[data-step-by]')) step(button);
    if (button.matches('[data-rest-skip]')) setEnd(0);
    if (button.matches('[data-rest-add]')) setEnd(end + 15000);
  });

  document.addEventListener('htmx:beforeRequest', (event) => {
    const form = event.target.closest('[data-rest-after]');
    sent = form && {
      step: find('[data-guided]').dataset.guided,
      end: Date.now() + Number(form.dataset.restAfter) * 1000,
    };
  });

  document.addEventListener('htmx:afterSwap', () => {
    const current = find('[data-guided]')?.dataset.guided;
    // A mesma série de volta quer dizer que houve erro: não descansa ainda.
    if (sent && sent.step !== current) setEnd(sent.end);
    sent = null;
    show();
    keepAwake();
  });

  document.addEventListener('visibilitychange', keepAwake);
  setEnd(end);
  keepAwake();
})();
