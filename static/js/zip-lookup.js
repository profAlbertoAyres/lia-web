// Completa o endereço pelo CEP, no ViaCEP. Só o CEP sai do navegador.
(() => {
  const zip = document.getElementById('id_zip_code');
  const note = document.getElementById('zip-note');
  if (!zip || !note) return;

  const getField = (name) => document.getElementById(`id_${name}`);
  const show = (text) => {
    note.textContent = text;
    note.hidden = !text;
  };
  let lastZip = zip.value.replace(/\D/g, '');

  zip.addEventListener('input', async () => {
    const digits = zip.value.replace(/\D/g, '');
    if (digits === lastZip) return;
    lastZip = digits;
    show('');
    if (digits.length !== 8) return;

    show(gettext('Buscando o endereço…'));
    let data;
    try {
      const response = await fetch(`https://viacep.com.br/ws/${digits}/json/`, {
        signal: AbortSignal.timeout(8000),
      });
      if (!response.ok) throw new Error(response.status);
      data = await response.json();
    } catch {
      if (digits === lastZip) show(gettext('Não foi possível buscar o CEP. Preencha o endereço.'));
      return;
    }
    // A pessoa pode ter trocado o CEP durante a busca.
    if (digits !== lastZip) return;
    if (data.erro) {
      show(gettext('CEP não encontrado. Confira ou preencha o endereço.'));
      return;
    }
    show('');
    // O CEP único da cidade não traz rua nem bairro: limpa os do CEP anterior.
    getField('street').value = data.logradouro;
    getField('district').value = data.bairro;
    getField('city').value = data.localidade;
    getField('state').value = data.uf;
    if (document.activeElement === zip) {
      getField(data.logradouro ? 'number' : 'street').focus();
    }
  });
})();
