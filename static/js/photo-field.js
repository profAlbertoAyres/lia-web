// Foto do perfil: mostra a escolhida, remove e reduz a que passa do limite.
// Nada muda no servidor antes de salvar.
(() => {
  const MAX_SIDE = 1600;
  const JPEG_QUALITY = 0.85;

  const input = document.querySelector('input[data-max-bytes]');
  if (!input) return;

  const maxBytes = Number(input.dataset.maxBytes);
  const warning = document.getElementById('photo-warning');
  const text = document.getElementById('photo-warning-text');
  const reduceButton = document.getElementById('photo-reduce');
  const chooseButton = document.getElementById('photo-choose');
  const image = document.getElementById('photo-image');
  const pick = document.getElementById('photo-pick');
  const clear = document.getElementById('photo-clear');
  const removeButton = document.getElementById('photo-remove');
  const note = document.getElementById('photo-note');
  const removed = document.getElementById('photo-removed');
  const undoButton = document.getElementById('photo-undo');
  const savedPhoto = image.getAttribute('src');

  // Arredonda para cima: 5,04 MB aparece como 5,1 MB, nunca como 5 MB.
  const toMB = (bytes) =>
    (Math.ceil((bytes / 1024 / 1024) * 10) / 10).toLocaleString('pt-BR');

  // Mostra no quadro a foto escolhida, a salva ou nenhuma.
  function render(noteText = '') {
    const file = input.files[0];
    if (image.src.startsWith('blob:')) URL.revokeObjectURL(image.src);
    const source = file ? URL.createObjectURL(file) : !clear.checked && savedPhoto;
    if (source) image.src = source;
    else image.removeAttribute('src');
    image.hidden = !source;

    const action = source ? gettext('Trocar foto') : gettext('Adicionar foto');
    pick.title = action;
    pick.querySelector('span').textContent = action;
    pick.querySelector('i').className = `bi bi-${source ? 'arrow-repeat' : 'camera'}`;
    removeButton.hidden = !source;
    clear.disabled = !source && !clear.checked;
    note.textContent = noteText;
    note.hidden = !noteText;
    removed.hidden = !clear.checked;
  }

  function reset() {
    warning.hidden = true;
    input.setCustomValidity('');
  }

  function warn(message, canReduce) {
    text.textContent = message;
    reduceButton.hidden = !canReduce;
    warning.hidden = false;
    // Impede salvar o perfil enquanto a foto não for resolvida.
    input.setCustomValidity(gettext('Reduza a foto ou escolha outra.'));
  }

  async function reduce(file) {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext('2d');
    // O JPEG não tem transparência: sem isto, o fundo ficaria preto.
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const blob = await new Promise((resolve) => {
      canvas.toBlob(resolve, 'image/jpeg', JPEG_QUALITY);
    });
    if (!blob || blob.size > maxBytes) throw new Error('Foto não reduzida');
    const name = file.name.replace(/\.[^.]*$/, '') + '.jpg';
    return new File([blob], name, { type: 'image/jpeg' });
  }

  input.addEventListener('change', () => {
    reset();
    const file = input.files[0];
    // Uma foto nova dispensa a remoção da anterior.
    if (file) clear.checked = false;
    render(file && gettext('Salve o perfil para enviar.'));
    if (file && file.size > maxBytes) {
      warn(
        interpolate(
          gettext('Esta foto tem %s MB, e o limite é %s MB. Podemos reduzir o tamanho para enviar. Deseja continuar?'),
          [toMB(file.size), toMB(maxBytes)],
        ),
        true,
      );
    }
  });

  reduceButton.addEventListener('click', async () => {
    const original = input.files[0];
    reduceButton.disabled = true;
    try {
      const reduced = await reduce(original);
      // A pessoa pode ter escolhido outra foto durante a redução.
      if (input.files[0] !== original) return;
      const transfer = new DataTransfer();
      transfer.items.add(reduced);
      input.files = transfer.files;
      reset();
      render(gettext('Foto reduzida. Salve o perfil para enviar.'));
    } catch {
      if (input.files[0] !== original) return;
      warn(gettext('Não foi possível reduzir esta foto. Escolha outra.'), false);
    } finally {
      reduceButton.disabled = false;
    }
  });

  chooseButton.addEventListener('click', () => {
    input.value = '';
    reset();
    render();
    input.click();
  });

  // Marcada, remove também a foto recém-escolhida.
  clear.addEventListener('change', () => {
    input.value = '';
    clear.checked = Boolean(savedPhoto);
    reset();
    render();
    (clear.checked ? undoButton : input).focus();
  });

  undoButton.addEventListener('click', () => {
    clear.checked = false;
    render();
    input.focus();
  });
})();
