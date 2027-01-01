// Mostra e esconde a senha. O botão fica no mesmo grupo do campo e traz
// o atributo data-password-toggle.
(() => {
  document.querySelectorAll('[data-password-toggle]').forEach((button) => {
    const input = button.closest('.input-group').querySelector('input');
    const icon = button.querySelector('.bi');

    const setVisible = (visible) => {
      input.type = visible ? 'text' : 'password';
      icon.classList.toggle('bi-eye', !visible);
      icon.classList.toggle('bi-eye-slash', visible);
      button.setAttribute(
        'aria-label',
        visible ? gettext('Esconder senha') : gettext('Mostrar senha'),
      );
    };

    button.addEventListener('click', () => {
      setVisible(input.type === 'password');
    });
    // Volta a esconder no envio, para o navegador não guardar como texto comum.
    input.form.addEventListener('submit', () => setVisible(false));
  });
})();
