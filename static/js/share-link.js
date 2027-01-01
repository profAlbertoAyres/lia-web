// Copia ou compartilha um endereço, nos botões com data-copy-link e data-share-link.
(() => {
  function copyWithSelection(text) {
    const area = document.createElement('textarea');
    area.value = text;
    area.style.position = 'fixed';
    document.body.append(area);
    area.select();
    const copied = document.execCommand('copy');
    area.remove();
    if (!copied) throw new Error('Link não copiado');
  }

  document.querySelectorAll('[data-copy-link]').forEach((button) => {
    const label = button.querySelector('span');
    const original = label.textContent;
    let timer;
    button.hidden = false;
    button.addEventListener('click', async () => {
      const link = button.dataset.copyLink;
      try {
        // Sem HTTPS, como no teste pelo celular, só existe a forma antiga.
        if (navigator.clipboard) await navigator.clipboard.writeText(link);
        else copyWithSelection(link);
        label.textContent = gettext('Link copiado');
      } catch {
        label.textContent = gettext('Não foi possível copiar');
      }
      button.focus();
      clearTimeout(timer);
      timer = setTimeout(() => { label.textContent = original; }, 2500);
    });
  });

  document.querySelectorAll('[data-share-link]').forEach((button) => {
    if (!navigator.share) return;
    button.hidden = false;
    button.addEventListener('click', () => {
      const { shareLink: url, shareTitle: title } = button.dataset;
      // Fechar a janela de compartilhar sem escolher não é erro.
      navigator.share({ url, title }).catch(() => {});
    });
  });
})();
