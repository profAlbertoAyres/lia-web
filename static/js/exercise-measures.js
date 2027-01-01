// Mostra só as metas (repetições, tempo ou distância) dos exercícios escolhidos.
(() => {
  const picker = document.querySelector('[data-record-picker]');
  const targets = document.querySelectorAll('[data-measure]');

  const update = () => {
    targets.forEach((target) => {
      target.hidden = !picker.querySelector(`[data-record][data-kind="${target.dataset.measure}"]`);
    });
  };

  picker.addEventListener('record:change', update);
  update();
})();
