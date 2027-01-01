// Sugere o endereço da página a partir do nome, até a pessoa editar o campo.
// Onde houver data-subdomain-preview, mostra o endereço completo.
(() => {
  const name = document.getElementById('id_name');
  // Buscado a cada uso: a conferência pelo htmx troca o campo.
  const getSubdomain = () => document.getElementById('id_subdomain');
  if (!name || !getSubdomain()) return;

  const preview = document.querySelector('[data-subdomain-preview]');
  const showPreview = () => {
    if (!preview) return;
    const value = getSubdomain().value.trim().toLowerCase();
    preview.hidden = value === '';
    preview.querySelector('strong').textContent =
      value + preview.dataset.subdomainPreview;
  };
  // Endereço recusado pelo servidor: só volta a mostrar quando for corrigido.
  const refreshPreview = () => {
    if (!getSubdomain().classList.contains('is-invalid')) showPreview();
    else if (preview) preview.hidden = true;
  };
  refreshPreview();
  // Só no fim da troca o campo recebe a classe de erro.
  document.addEventListener('htmx:afterSettle', refreshPreview);

  let edited = getSubdomain().value !== '';
  document.addEventListener('input', (event) => {
    if (event.target !== getSubdomain()) return;
    edited = event.target.value !== '';
    showPreview();
  });
  name.addEventListener('input', () => {
    if (edited) return;
    getSubdomain().value = name.value
      .normalize('NFD')
      .toLowerCase()
      .replace(/[^a-z0-9]/g, '')
      .slice(0, 50);
    showPreview();
  });
})();
