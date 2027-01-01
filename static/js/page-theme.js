// Aparência da página do professor: prévia, contraste e ajuste automático.
// A conta de contraste (WCAG 2) é a mesma de showcase/colors.py.
(() => {
  const form = document.getElementById('theme-form');
  const preview = document.getElementById('theme-preview');
  const fixButton = document.getElementById('theme-fix');
  const saveButton = form.querySelector('[type="submit"]');
  const NAMES = ['background', 'surface', 'text', 'primary', 'accent'];
  const MIN_CONTRAST = Number(form.dataset.minContrast);
  const inputs = Object.fromEntries(
    NAMES.map((name) => [name, document.getElementById(`id_${name}`)]),
  );

  const toRgb = (color) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16));
  const luminance = (color) => {
    const [red, green, blue] = toRgb(color).map((value) => {
      const part = value / 255;
      return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
  };
  const contrast = (first, second) => {
    const [darker, lighter] = [luminance(first), luminance(second)].sort((a, b) => a - b);
    return (lighter + 0.05) / (darker + 0.05);
  };
  const textOn = (color) => (
    contrast('#ffffff', color) >= contrast('#000000', color) ? '#ffffff' : '#000000'
  );
  const mix = (from, to, amount) => {
    const target = toRgb(to);
    return `#${toRgb(from)
      .map((value, i) => Math.round(value + (target[i] - value) * amount))
      .map((value) => value.toString(16).padStart(2, '0'))
      .join('')}`;
  };

  const getColors = () => Object.fromEntries(NAMES.map((name) => [name, inputs[name].value]));

  const getAdvice = (letter, back, name) => {
    const isLetterDarker = luminance(letter) <= luminance(back);
    if (name === 'text') {
      return isLetterDarker
        ? gettext('Difícil de ler: escureça o texto ou clareie o fundo.')
        : gettext('Difícil de ler: clareie o texto ou escureça o fundo.');
    }
    return isLetterDarker
      ? gettext('Difícil de ler: escureça a cor principal ou clareie o fundo.')
      : gettext('Difícil de ler: clareie a cor principal ou escureça o fundo.');
  };

  const update = () => {
    const colors = getColors();
    NAMES.forEach((name) => preview.style.setProperty(`--page-${name}`, colors[name]));
    preview.style.setProperty('--page-on-primary', textOn(colors.primary));
    preview.style.setProperty('--page-on-accent', textOn(colors.accent));
    // O mesmo limite de PageTheme.is_dark.
    preview.parentElement.dataset.bsTheme = luminance(colors.background) < 0.18 ? 'dark' : 'light';

    let isReadable = true;
    document.querySelectorAll('[data-pair]').forEach((item) => {
      const [letter, back] = item.dataset.pair.split(' ');
      const isGood = contrast(colors[letter], colors[back]) >= MIN_CONTRAST;
      item.querySelector('.bi').className = `bi bi-${isGood ? 'check-circle' : 'exclamation-triangle'}`;
      item.querySelector('[data-result]').textContent = isGood
        ? gettext('Boa leitura.')
        : getAdvice(colors[letter], colors[back], letter);
      item.classList.toggle('is-bad', !isGood);
      isReadable &&= isGood;
    });
    fixButton.hidden = isReadable;
    saveButton.disabled = !isReadable;
  };

  // Tom mais próximo que se lê nos dois fundos; indefinido se não houver.
  const findReadable = (color, backs) => {
    for (let step = 0; step <= 50; step += 1) {
      const found = ['#000000', '#ffffff']
        .map((end) => mix(color, end, step / 50))
        .find((option) => backs.every((back) => contrast(option, back) >= MIN_CONTRAST));
      if (found) return found;
    }
    return undefined;
  };

  const fix = () => {
    const colors = getColors();
    // Fundos muito diferentes entre si: o do cartão se aproxima do da página.
    for (let step = 0; step <= 20; step += 1) {
      const surface = mix(colors.surface, colors.background, step / 20);
      const backs = [colors.background, surface];
      const text = findReadable(colors.text, backs);
      const primary = findReadable(colors.primary, backs);
      if (text && primary) {
        Object.assign(colors, { surface, text, primary });
        break;
      }
    }
    NAMES.forEach((name) => { inputs[name].value = colors[name]; });
    update();
  };

  // O mesmo formato de PageTheme.logo_shape: deitada, a logo aparece sem o nome.
  const logo = document.getElementById('preview-logo');
  const fitLogo = () => {
    const ratio = logo.naturalWidth / logo.naturalHeight;
    const isWide = ratio >= 1.5;
    logo.classList.toggle('is-tall', ratio < 0.9);
    logo.classList.toggle('is-square', ratio >= 0.9 && !isWide);
    document.getElementById('preview-name').hidden = !logo.hidden && isWide;
  };

  const showImage = (name) => {
    const input = document.getElementById(`id_${name}`);
    const clear = document.getElementById(`${name}-clear_id`);
    const image = document.getElementById(`preview-${name}`);
    const note = document.getElementById(`${name}-note`);
    const saved = image.getAttribute('src');
    const empty = image.dataset.default ?? '';

    const show = (source) => {
      if (source) image.src = source;
      else image.removeAttribute('src');
      image.hidden = !source;
      image.classList.toggle('is-default', source === empty);
      if (name === 'logo') fitLogo();
    };
    input.addEventListener('change', () => {
      const [file] = input.files;
      note.textContent = '';
      if (!file) {
        show(clear?.checked ? empty : saved);
        return;
      }
      if (clear) clear.checked = false;
      if (file.size > Number(form.dataset.maxBytes)) {
        note.textContent = gettext('A imagem deve ter no máximo 10 MB. Escolha outra.');
        input.value = '';
        show(saved);
        return;
      }
      image.onload = () => {
        const isSmall = image.naturalWidth < Number(input.dataset.minWidth);
        note.textContent = isSmall
          ? interpolate(gettext('Esta imagem tem só %s px de largura e pode ficar sem nitidez.'), [image.naturalWidth])
          : '';
        image.onload = null;
      };
      show(URL.createObjectURL(file));
    });
    clear?.addEventListener('change', () => {
      input.value = '';
      note.textContent = '';
      show(clear.checked ? empty : saved);
    });
  };

  NAMES.forEach((name) => inputs[name].addEventListener('input', update));
  document.querySelectorAll('[data-palette]').forEach((button) => {
    button.addEventListener('click', () => {
      button.dataset.palette.split(' ').forEach((color, i) => { inputs[NAMES[i]].value = color; });
      update();
    });
  });
  fixButton.addEventListener('click', fix);
  ['cover', 'logo'].forEach(showImage);
  logo.addEventListener('load', fitLogo);
  fitLogo();
  document.getElementById('theme-palettes').hidden = false;
  update();
})();
