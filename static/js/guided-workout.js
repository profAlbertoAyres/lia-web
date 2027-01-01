// Treino guiado: botões de mais e menos, contagem do exercício por tempo,
// relógio do descanso e bip.
(() => {
  const KEY = 'rest-end';
  let end = Number(sessionStorage.getItem(KEY));
  let timer = null;
  let audio = null;
  let wakeLock = null;
  let sent = null;
  // Contagem do exercício por tempo: etapa da série e hora em que acaba.
  let count = null;

  const find = (selector) => document.querySelector(selector);
  const findAll = (selector) => [...document.querySelectorAll(selector)];

  const formatClock = (until) => {
    const seconds = Math.ceil((until - Date.now()) / 1000);
    return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
  };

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
    find('[data-work]').hidden = isResting;
    if (isResting) find('[data-rest-clock]').textContent = formatClock(end);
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

  const getStages = () => {
    const fields = findAll('.run-stages input');
    return fields.filter((_, index) => index % 2 === 0).map((target, index) => ({
      target, load: fields[index * 2 + 1].value,
    }));
  };

  const closeCount = () => {
    clearInterval(count?.timer);
    count = null;
    findAll('[data-count]').forEach((element) => { element.hidden = true; });
    findAll('[data-count-hide]').forEach((element) => { element.hidden = false; });
  };

  const showCount = () => {
    const { stages, index } = count;
    const { load } = stages[index];
    find('[data-count-clock]').textContent = formatClock(count.end);
    find('[data-count-label]').textContent = [
      stages.length > 1 && interpolate(gettext('Parte %s de %s'), [index + 1, stages.length]),
      load && `${load} kg`,
    ].filter(Boolean).join(' · ');
  };

  // Passa para a próxima etapa com tempo; sem ela, a série acabou.
  const nextStage = (from) => {
    const index = count.stages.findIndex((stage, position) => position >= from && Number(stage.target.value) > 0);
    if (index < 0) return false;
    count.index = index;
    count.end = Date.now() + Number(count.stages[index].target.value) * 1000;
    showCount();
    return true;
  };

  const tickCount = () => {
    if (count.end > Date.now()) {
      showCount();
      return;
    }
    beep();
    if (nextStage(count.index + 1)) return;
    closeCount();
    const form = find('[data-work]');
    form.requestSubmit(form.querySelector('[type=submit]'));
  };

  const startCount = () => {
    count = { stages: getStages() };
    if (!nextStage(0)) {
      count = null;
      return;
    }
    count.timer = setInterval(tickCount, 250);
    findAll('[data-count]').forEach((element) => { element.hidden = false; });
    findAll('[data-count-hide]').forEach((element) => { element.hidden = true; });
  };

  // Parou antes: fica o tempo que fez, para conferir e concluir.
  const stopCount = () => {
    const { stages, index } = count;
    const left = Math.ceil((count.end - Date.now()) / 1000);
    stages.forEach(({ target }, position) => {
      if (position === index) target.value = Math.max(0, Number(target.value) - left);
      if (position > index) target.value = 0;
    });
    closeCount();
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
    if (button.matches('[data-count-start]')) startCount();
    if (button.matches('[data-count-stop]')) stopCount();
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
    clearInterval(count?.timer);
    count = null;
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
