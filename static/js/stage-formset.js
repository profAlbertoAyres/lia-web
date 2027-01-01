// Adiciona e remove etapas da série (drop-set) nos formulários de treino.
(() => {
  const renumber = (formset) => {
    const { prefix } = formset.dataset;
    const pattern = new RegExp(`${prefix}-(\\d+|__prefix__)-`);
    const rows = formset.querySelectorAll('.stage');
    rows.forEach((row, index) => {
      row.querySelector('.stage-number').textContent = index + 1;
      row.querySelectorAll('[id], [name], [for]').forEach((element) => {
        ['id', 'name', 'for'].forEach((attribute) => {
          const value = element.getAttribute(attribute);
          if (value) {
            element.setAttribute(attribute, value.replace(pattern, `${prefix}-${index}-`));
          }
        });
      });
    });
    formset.querySelector(`[name="${prefix}-TOTAL_FORMS"]`).value = rows.length;
    formset.querySelector('[data-add-stage]').hidden = rows.length >= Number(formset.dataset.max);
  };

  document.addEventListener('click', (event) => {
    const button = event.target.closest('[data-add-stage], [data-remove-stage]');
    if (!button) return;
    const formset = button.closest('.stage-formset');
    if (button.matches('[data-add-stage]')) {
      const row = formset.querySelector('template').content.cloneNode(true);
      formset.querySelector('.stages').append(row);
      renumber(formset);
      formset.querySelector('.stage:last-child input').focus();
    } else {
      button.closest('.stage').remove();
      renumber(formset);
    }
  });
})();
