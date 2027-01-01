// Esconde e mostra o menu lateral do computador e lembra a escolha.
// Carregado antes do menu, para ele não piscar ao abrir a página.
(() => {
  const KEY = 'sidebar-hidden';
  const root = document.documentElement;

  const read = () => {
    try { return localStorage.getItem(KEY) === '1'; } catch { return false; }
  };
  const save = (hidden) => {
    try { localStorage.setItem(KEY, hidden ? '1' : '0'); } catch { /* sem armazenamento, vale só nesta página */ }
  };
  const apply = (hidden) => {
    root.classList.toggle('sidebar-hidden', hidden);
    document.getElementById('sidebar-toggle')?.setAttribute('aria-expanded', String(!hidden));
  };

  apply(read());
  document.addEventListener('DOMContentLoaded', () => {
    apply(read());
    document.getElementById('sidebar-toggle')?.addEventListener('click', () => {
      const hidden = !root.classList.contains('sidebar-hidden');
      save(hidden);
      apply(hidden);
    });
  });
})();
