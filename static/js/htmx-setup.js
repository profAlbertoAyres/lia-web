// Ajustes do htmx: avisa quando uma ação falha e trata o fim da sessão.
(() => {
  htmx.config.timeout = 15000;
  // Não guarda no navegador cópias de telas com dados de alunos.
  htmx.config.historyCacheSize = 0;

  const clearError = () => document.querySelector('.app-error')?.remove();

  const showError = (text) => {
    clearError();
    const alert = document.createElement('div');
    alert.className = 'alert alert-danger app-error';
    alert.setAttribute('role', 'alert');
    alert.textContent = text;
    document.body.append(alert);
  };

  const noConnection = () => showError(gettext('Sem resposta do sistema. Confira sua internet e tente de novo.'));

  document.addEventListener('htmx:beforeRequest', clearError);
  document.addEventListener('htmx:sendError', noConnection);
  document.addEventListener('htmx:timeout', noConnection);
  document.addEventListener('htmx:responseError', () => {
    showError(gettext('Não foi possível concluir. Atualize a página e tente de novo.'));
  });

  // Com a sessão encerrada, a resposta é a tela de login: recarrega a página.
  document.addEventListener('htmx:beforeSwap', (event) => {
    const { xhr } = event.detail;
    if (xhr.status === 200 && !/class="app-main"|data-fragment/.test(xhr.responseText)) {
      event.detail.shouldSwap = false;
      location.reload();
    }
  });
})();
