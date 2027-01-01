// Avisos no canto da tela: somem sozinhos, menos o erro, que fica até fechar.
(() => {
  const delays = { success: 5000, info: 5000, warning: 8000 };

  const start = () => {
    document.querySelectorAll('.app-toasts .toast:not([data-started])').forEach((element) => {
      element.dataset.started = '';
      const level = Object.keys(delays).find((name) => element.classList.contains(`toast-${name}`));
      const toast = new bootstrap.Toast(element, level ? { delay: delays[level] } : { autohide: false });
      element.addEventListener('hidden.bs.toast', () => element.remove());
      toast.show();
    });
  };

  start();
  // Avisos que chegam com uma troca do htmx.
  document.addEventListener('htmx:afterSettle', start);
})();
