// Escolha de registros na janela de pesquisa (includes/record_picker.html).
(() => {
  const setup = (box) => {
    const multiple = 'multiple' in box.dataset;
    const modalElement = box.querySelector('.modal');
    const [search, results, all, status, confirm] = [
      '[type="search"]', '[data-record-results]', '[data-record-all]',
      '[data-record-status]', '[data-record-confirm]',
    ].map((selector) => modalElement.querySelector(selector));
    const chosen = box.querySelector('[data-record-chosen]');
    const open = box.querySelector('.record-open');
    const clear = box.querySelector('[data-record-clear]');
    const template = box.querySelector('template');
    // Marcados na janela e ainda não adicionados.
    const picked = new Map();

    // Fora do formulário e dos cartões, a janela fica por cima de tudo.
    (box.closest('.app-shell') ?? document.body).append(modalElement);
    const modal = new bootstrap.Modal(modalElement);

    const isChosen = (id) => Boolean(chosen.querySelector(`[data-record="${id}"]`));

    const changed = () => {
      open.hidden = !multiple && chosen.children.length > 0;
      if (clear) clear.hidden = chosen.children.length < 2;
      box.dispatchEvent(new CustomEvent('record:change', { bubbles: true }));
    };

    const add = ({ recordChoose: id, name, detail, kind, kindLabel }) => {
      const item = template.content.firstElementChild.cloneNode(true);
      // O molde com campos próprios usa o número e a medida do registro.
      if (item.innerHTML.includes('__record__')) {
        item.innerHTML = item.innerHTML.replaceAll('__record__', id).replaceAll('__kind__', kindLabel);
      }
      item.dataset.record = id;
      item.dataset.kind = kind;
      item.querySelector('input').value = id;
      item.querySelector('[data-record-name]').textContent = name;
      item.querySelector('[data-record-detail]').textContent = detail;
      item.querySelector('[data-record-remove]').setAttribute(
        'aria-label', interpolate(gettext('Remover %(name)s'), { name }, true),
      );
      if (!multiple) chosen.replaceChildren();
      chosen.append(item);
      box.classList.remove('is-invalid');
    };

    // As opções à vista que ainda não estão no formulário.
    const getFree = () => [...results.querySelectorAll('[data-record-choose]:not(:disabled)')];

    const showPicked = () => {
      const free = getFree();
      free.forEach((option) => {
        option.setAttribute('aria-pressed', picked.has(option.dataset.recordChoose));
      });
      status.textContent = [...picked.values()].map(({ name }) => name).join(', ');
      confirm.disabled = !picked.size;
      confirm.textContent = picked.size
        ? interpolate(gettext('Adicionar (%(count)s)'), { count: picked.size }, true)
        : gettext('Adicionar');
      all.hidden = free.length < 2;
      all.textContent = free.every((option) => picked.has(option.dataset.recordChoose))
        ? gettext('Desmarcar todos')
        : gettext('Selecionar todos');
    };

    const toggle = (option, isOn) => {
      const id = option.dataset.recordChoose;
      if (isOn) picked.set(id, { ...option.dataset });
      else picked.delete(id);
    };

    box.addEventListener('click', (event) => {
      if (event.target.closest('[data-record-open]')) modal.show();
      const remove = event.target.closest('[data-record-remove]');
      if (remove) remove.closest('[data-record]').remove();
      else if (event.target.closest('[data-record-clear]')) chosen.replaceChildren();
      else return;
      changed();
      open.focus();
    });

    results.addEventListener('click', (event) => {
      const option = event.target.closest('[data-record-choose]');
      if (!option) return;
      if (multiple) {
        toggle(option, !picked.has(option.dataset.recordChoose));
        showPicked();
      } else {
        add(option.dataset);
        changed();
        modal.hide();
      }
    });

    if (multiple) {
      // A lista muda a cada pesquisa: as marcas voltam, e quem já foi adicionado fica travado.
      results.addEventListener('htmx:afterSwap', () => {
        results.querySelectorAll('[data-record-choose]').forEach((option) => {
          option.disabled = isChosen(option.dataset.recordChoose);
        });
        showPicked();
      });
      all.addEventListener('click', () => {
        const free = getFree();
        const isOn = !free.every((option) => picked.has(option.dataset.recordChoose));
        free.forEach((option) => toggle(option, isOn));
        showPicked();
      });
      confirm.addEventListener('click', () => {
        picked.forEach(add);
        changed();
        modal.hide();
        if (box.closest('[data-submit-on-pick]')) box.closest('form').requestSubmit();
      });
    }

    modalElement.addEventListener('show.bs.modal', () => htmx.trigger(search, 'record:load'));
    modalElement.addEventListener('shown.bs.modal', () => {
      // No celular, o teclado cobriria a lista.
      if (matchMedia('(pointer: fine)').matches) search.focus();
    });
    modalElement.addEventListener('hidden.bs.modal', () => {
      htmx.trigger(search, 'htmx:abort');
      search.value = '';
      results.replaceChildren();
      picked.clear();
      if (multiple) showPicked();
      (open.hidden ? chosen.querySelector('[data-record-open]') : open).focus();
    });
  };

  document.querySelectorAll('[data-record-picker]').forEach(setup);
})();
