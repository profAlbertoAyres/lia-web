// Mostra só os campos que valem para a forma de cobrança escolhida.
(() => {
  const kind = document.querySelector('[name="kind"]');
  const fields = [...document.querySelectorAll('[data-kinds]')];

  const update = () => fields.forEach((field) => {
    const kinds = field.dataset.kinds.split(' ');
    field.closest('[class*="col-"]').hidden = !kinds.includes(kind.value);
  });

  kind.addEventListener('change', update);
  update();
})();
