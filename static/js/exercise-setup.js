// Copia as séries e as cargas do primeiro exercício para os outros.
(() => {
  const picker = document.querySelector('.exercise-picker');
  const help = document.querySelector('[data-setup-help]');
  const repeat = document.querySelector('[data-setup-repeat]');
  const getSetups = () => [...picker.querySelectorAll('[data-record-chosen] > [data-record]')];
  // Repetições não servem para um exercício medido por tempo.
  const getTargets = () => {
    const [first, ...others] = getSetups();
    return others.filter((setup) => setup.dataset.kind === first.dataset.kind);
  };
  const getStages = (setup) => [...setup.querySelectorAll('.stage')];
  const getInputs = (setup) => [
    ...setup.querySelectorAll('.exercise-setup-sets input, .stage input'),
  ];

  const update = () => {
    help.hidden = !getSetups().length;
    repeat.hidden = !getTargets().length;
  };

  repeat.addEventListener('click', () => {
    const [first] = getSetups();
    const count = getStages(first).length;
    getTargets().forEach((setup) => {
      while (getStages(setup).length < count) setup.querySelector('[data-add-stage]').click();
      while (getStages(setup).length > count) {
        getStages(setup).at(-1).querySelector('[data-remove-stage]').click();
      }
      const inputs = getInputs(setup);
      getInputs(first).forEach((input, index) => { inputs[index].value = input.value; });
    });
    repeat.focus();
  });

  picker.addEventListener('record:change', update);
  update();
})();
