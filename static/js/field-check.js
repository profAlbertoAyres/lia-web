// Conferência de um campo pelo htmx: descarta a resposta que não serve mais.
// Sem resposta do servidor, nada aparece: o envio confere tudo de novo.
document.addEventListener('htmx:beforeSwap', (event) => {
  const { elt, parameters } = event.detail.requestConfig;
  const input = elt.querySelector('input');
  const changed = input.value !== parameters[input.name];
  // O cadastro pode ter sido encerrado: a resposta vem de outra tela.
  const otherPage = !event.detail.xhr.responseText.includes(`id="${elt.id}"`);
  if (changed || otherPage) event.detail.shouldSwap = false;
});
