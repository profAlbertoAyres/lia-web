// Verificação contra robôs (ALTCHA), escondida: o navegador resolve ao abrir a página.
document.querySelectorAll('altcha-widget').forEach((widget) => {
  const form = widget.closest('form');
  const LIMIT = 20000; // Depois disso envia assim mesmo, e o servidor explica.
  // O componente pode ainda estar carregando.
  const getState = () => widget.getState?.() ?? 'unverified';
  let waiting = null;

  // O componente tem uma caixa obrigatória, escondida: sem isto, o navegador
  // barra o envio sem avisar. Ele a refaz a cada mudança, daí ser no clique.
  const release = () => {
    const box = widget.querySelector('input[type="checkbox"]');
    if (box) box.required = false;
  };
  form.addEventListener('click', release, true);

  const send = () => {
    const { button, timer } = waiting;
    clearTimeout(timer);
    button?.removeAttribute('disabled');
    waiting = null;
    form.dataset.captchaDone = '';
    release();
    form.requestSubmit(button);
  };

  // Quem envia antes de a conta terminar não vê erro: o envio espera.
  document.addEventListener('submit', (event) => {
    if (event.target !== form || 'captchaDone' in form.dataset) return;
    if (!['unverified', 'verifying'].includes(getState())) return;
    event.preventDefault();
    event.stopPropagation();
    if (waiting) return;
    const button = event.submitter;
    button?.setAttribute('disabled', '');
    waiting = { button, timer: setTimeout(send, LIMIT) };
  }, true);

  const update = () => {
    const failed = getState() === 'error';
    form.querySelector('[data-captcha-error]').hidden = !failed;
    if (waiting && (failed || getState() === 'verified')) send();
  };
  // O componente avisa antes de preencher o campo escondido.
  widget.addEventListener('statechange', () => setTimeout(update));
  update();
});
