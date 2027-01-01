// Adiciona e remove linhas de um formset. A linha em branco não é salva.
(() => {
  const rows = document.querySelector('[data-rows]');
  const addButton = document.querySelector('[data-row-add]');
  if (!rows || !addButton) return;

  const { rows: prefix } = rows.dataset;
  const template = rows.querySelector('template');
  const total = document.getElementById(`id_${prefix}-TOTAL_FORMS`);
  const limit = Number(document.getElementById(`id_${prefix}-MAX_NUM_FORMS`).value);

  const update = () => {
    addButton.hidden = Number(total.value) >= limit;
  };
  const prepare = (row) => {
    const button = row.querySelector('[data-row-remove]');
    button.hidden = false;
    button.addEventListener('click', () => {
      row.querySelectorAll('input').forEach((input) => { input.value = ''; });
      row.hidden = true;
      addButton.focus();
    });
  };

  rows.querySelectorAll('[data-row]').forEach(prepare);
  addButton.addEventListener('click', () => {
    const holder = document.createElement('template');
    holder.innerHTML = template.innerHTML.replaceAll('__prefix__', total.value);
    const row = holder.content.querySelector('[data-row]');
    total.value = Number(total.value) + 1;
    rows.append(row);
    prepare(row);
    row.querySelector('input').focus();
    update();
  });
  update();
})();
