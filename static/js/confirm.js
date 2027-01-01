// Janela de confirmação. O botão dela repete o nome do botão tocado.
// Botão de envio: data-confirm="Pergunta?" e, se preciso, data-confirm-note.
// Link para uma página de confirmação: data-confirm-page traz o texto dela para a janela.
(() => {
  const element = document.getElementById('confirm-modal');
  const title = element.querySelector('.modal-title');
  const body = element.querySelector('[data-confirm-body]');
  const ok = element.querySelector('[data-confirm-ok]');
  let pending = null;
  let confirmed = null;

  const ask = (question, content, label, action) => {
    pending = action;
    title.textContent = question;
    body.replaceChildren(...content);
    body.hidden = !content.length;
    ok.textContent = label;
    bootstrap.Modal.getOrCreateInstance(element).show();
  };

  ok.addEventListener('click', () => {
    const action = pending;
    pending = null; // evita envio duplo
    bootstrap.Modal.getInstance(element).hide();
    action?.();
  });

  document.addEventListener('submit', (event) => {
    const button = event.submitter;
    if (!button?.dataset.confirm) return;
    if (button === confirmed) {
      confirmed = null;
      return;
    }
    event.preventDefault();
    const { confirm, confirmNote } = button.dataset;
    const label = button.textContent.trim() || button.title;
    ask(confirm, confirmNote ? [confirmNote] : [], label, () => {
      confirmed = button;
      event.target.requestSubmit(button);
    });
  });

  document.addEventListener('click', async (event) => {
    const link = event.target.closest('a[data-confirm-page]');
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    try {
      const response = await fetch(link.href);
      const page = new DOMParser().parseFromString(await response.text(), 'text/html');
      const panel = page.querySelector('.app-main .app-panel');
      const form = panel?.querySelector('form');
      const button = form?.querySelector('.btn-danger[type="submit"]');
      if (!response.ok || response.redirected || !button) throw new Error(response.status);
      const heading = panel.querySelector('h1');
      const content = [...panel.children].filter((child) => child !== heading && child !== form);
      ask(heading.textContent.trim(), content, button.textContent.trim(), () => {
        form.action = link.href;
        form.hidden = true;
        document.body.append(form);
        form.submit();
      });
    } catch {
      // A página de confirmação continua valendo.
      location.assign(link.href);
    }
  });
})();
