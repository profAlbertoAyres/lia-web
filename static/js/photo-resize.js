// Avisa quando a foto passa do limite e oferece reduzi-la antes do envio.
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
  const preview = document.getElementById('photo-preview');
  const previewImage = preview.querySelector('img');

  // Arredonda para cima: 5,04 MB aparece como 5,1 MB, nunca como 5 MB.
  const toMB = (bytes) =>
    (Math.ceil((bytes / 1024 / 1024) * 10) / 10).toLocaleString('pt-BR');

  function reset() {
    warning.hidden = true;
    preview.hidden = true;
    URL.revokeObjectURL(previewImage.src);
    previewImage.removeAttribute('src');
    input.setCustomValidity('');
  }

  function warn(message, canReduce) {
    text.textContent = message;
    reduceButton.hidden = !canReduce;
    warning.hidden = false;
    // Impede salvar o perfil enquanto a foto não for resolvida.
    input.setCustomValidity('Reduza a foto ou escolha outra.');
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
    if (file && file.size > maxBytes) {
      warn(
        `Esta foto tem ${toMB(file.size)} MB, e o limite é ${toMB(maxBytes)} MB. ` +
          'Podemos reduzir o tamanho para enviar. Deseja continuar?',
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
      previewImage.src = URL.createObjectURL(reduced);
      preview.hidden = false;
    } catch {
      if (input.files[0] !== original) return;
      warn('Não foi possível reduzir esta foto. Escolha outra.', false);
    } finally {
      reduceButton.disabled = false;
    }
  });

  chooseButton.addEventListener('click', () => {
    input.value = '';
    reset();
    input.click();
  });
})();
