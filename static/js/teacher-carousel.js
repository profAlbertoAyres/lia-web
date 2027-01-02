// Carrossel de professores: anda devagar da direita para a esquerda, sem fim.
// Sem JavaScript, ou com poucos professores, a lista continua comum.
(() => {
  const root = document.querySelector('[data-carousel]');
  const list = root?.querySelector('ul');
  if (!list) return;

  const SPEED = 30; // pixels por segundo
  const RESUME_AFTER = 4000; // ms parado depois de a pessoa mexer
  const buttons = root.querySelectorAll('[data-carousel-move]');
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const count = list.children.length;

  let step = 0; // largura do cartão com o espaço
  let visible = 0;
  let position = 0;
  let remaining = 0; // quanto falta andar depois do toque no botão
  let active = false;
  let hovering = false;
  let focused = false;
  let touch = null;
  let onScreen = true;
  let resumeAt = 0;
  let last = 0;

  const hold = () => { resumeAt = performance.now() + RESUME_AFTER; };

  const draw = () => {
    // O cartão que sai de um lado volta pelo outro.
    while (position >= step) {
      list.append(list.firstElementChild);
      position -= step;
    }
    while (position < 0) {
      list.prepend(list.lastElementChild);
      position += step;
    }
    list.style.transform = `translate3d(${-position}px, 0, 0)`;
    // As próximas fotos carregam antes de aparecer.
    [visible, visible + 1, count - 1].forEach((index) => {
      const photo = list.children[index]?.querySelector('img');
      if (photo) photo.loading = 'eager';
    });
  };

  const frame = (now) => {
    if (!active) return;
    const elapsed = Math.min(now - last, 50);
    last = now;
    if (Math.abs(remaining) > 0.5) {
      const part = remaining * Math.min(1, elapsed / 120);
      remaining -= part;
      position += part;
      draw();
    } else if (remaining) {
      position += remaining;
      remaining = 0;
      draw();
    } else if (onScreen && !hovering && !focused && touch === null && !calm.matches && now > resumeAt) {
      position += (SPEED * elapsed) / 1000;
      draw();
    }
    requestAnimationFrame(frame);
  };

  const measure = () => {
    const gap = parseFloat(getComputedStyle(list).columnGap);
    const width = list.firstElementChild.getBoundingClientRect().width + gap;
    if (step) position *= width / step;
    step = width;
    visible = Math.round((root.clientWidth + gap) / step);
    remaining = 0;
    const wasActive = active;
    active = count > visible;
    root.classList.toggle('is-moving', active);
    buttons.forEach((button) => { button.hidden = !active; });
    if (!active) {
      position = 0;
      list.style.transform = '';
      return;
    }
    draw();
    if (!wasActive) {
      last = performance.now();
      requestAnimationFrame(frame);
    }
  };

  // Para no começo de um cartão; se ele já está quase lá, vai ao seguinte.
  const move = (direction) => {
    const target = position + remaining;
    const edge = direction > 0 ? Math.floor(target / step) + 1 : Math.ceil(target / step) - 1;
    let distance = edge * step - target;
    if (Math.abs(distance) < step / 4) distance += direction * step;
    remaining += distance;
    hold();
  };

  buttons.forEach((button) => {
    button.addEventListener('click', () => move(Number(button.dataset.carouselMove)));
  });

  // Mouse em cima: para, para a pessoa ler e tocar no cartão.
  list.addEventListener('pointerenter', (event) => { hovering = event.pointerType === 'mouse'; });
  list.addEventListener('pointerleave', () => { hovering = false; });

  // Dedo: arrasta para os lados. A rolagem da página continua normal.
  list.addEventListener('pointerdown', (event) => {
    if (!active || event.pointerType === 'mouse') return;
    touch = event.clientX;
    remaining = 0;
  });
  list.addEventListener('pointermove', (event) => {
    if (touch === null || event.pointerType === 'mouse') return;
    position += touch - event.clientX;
    touch = event.clientX;
    draw();
  });
  ['pointerup', 'pointercancel'].forEach((name) => addEventListener(name, () => {
    if (touch === null) return;
    touch = null;
    hold();
  }));

  // Teclado: mostra o cartão escolhido, sem trocar a ordem enquanto a pessoa navega.
  list.addEventListener('focusin', (event) => {
    if (!active || !event.target.matches(':focus-visible')) return;
    focused = true;
    remaining = 0;
    const index = [...list.children].indexOf(event.target.closest('li'));
    position = Math.min(Math.max(position, (index + 1 - visible) * step), index * step);
    list.style.transform = `translate3d(${-position}px, 0, 0)`;
  });
  list.addEventListener('focusout', (event) => {
    if (!focused || list.contains(event.relatedTarget)) return;
    focused = false;
    hold();
    draw();
  });

  new IntersectionObserver(([entry]) => { onScreen = entry.isIntersecting; }).observe(root);
  new ResizeObserver(measure).observe(root);
})();
