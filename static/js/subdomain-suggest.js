// Sugere o endereço da página a partir do nome, até a pessoa editar o campo.
// Onde houver data-subdomain-preview, mostra o endereço completo.
(() => {
  const name = document.getElementById('id_name');
  const subdomain = document.getElementById('id_subdomain');
  if (!name || !subdomain) return;

  const preview = document.querySelector('[data-subdomain-preview]');
  const showPreview = () => {
    if (!preview) return;
    const value = subdomain.value.trim().toLowerCase();
    preview.hidden = value === '';
    preview.querySelector('strong').textContent =
      value + preview.dataset.subdomainPreview;
  };
  // Endereço recusado pelo servidor: só volta a mostrar quando for corrigido.
  if (!subdomain.classList.contains('is-invalid')) showPreview();

  let edited = subdomain.value !== '';
  subdomain.addEventListener('input', () => {
    edited = subdomain.value !== '';
    showPreview();
  });
  name.addEventListener('input', () => {
    if (edited) return;
    subdomain.value = name.value
      .normalize('NFD')
      .toLowerCase()
      .replace(/[^a-z0-9]/g, '')
      .slice(0, 50);
    showPreview();
  });
})();
