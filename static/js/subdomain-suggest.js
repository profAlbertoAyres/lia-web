// Sugere o endereço da página a partir do nome, até a pessoa editar o campo.
(() => {
  const name = document.getElementById('id_name');
  const subdomain = document.getElementById('id_subdomain');
  if (!name || !subdomain) return;

  let edited = subdomain.value !== '';
  subdomain.addEventListener('input', () => {
    edited = subdomain.value !== '';
  });
  name.addEventListener('input', () => {
    if (edited) return;
    subdomain.value = name.value
      .normalize('NFD')
      .toLowerCase()
      .replace(/[^a-z0-9]/g, '')
      .slice(0, 50);
  });
})();
