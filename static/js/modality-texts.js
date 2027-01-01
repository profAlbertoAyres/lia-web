// Mostra os textos só das modalidades marcadas.
(() => {
  const update = () => {
    document.querySelectorAll('[data-modality]').forEach((section) => {
      const box = document.querySelector(
        `input[name="modalities"][value="${section.dataset.modality}"]`,
      );
      section.hidden = !box.checked;
    });
  };
  document.querySelectorAll('input[name="modalities"]').forEach((box) => {
    box.addEventListener('change', update);
  });
  update();
})();
