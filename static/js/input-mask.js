// Formata telefone, CREF e CEP durante a digitação, nos campos com data-mask.
// O servidor confere e grava sem a máscara (core/fields.py).
(() => {
  const masks = {
    phone(value) {
      let digits = value.replace(/\D/g, '');
      // Número colado ou preenchido pelo celular com o código do Brasil.
      if (/^\s*\+55/.test(value) || /^55\d{11}$/.test(digits)) {
        digits = digits.slice(2);
      }
      digits = digits.slice(0, 11);
      const split = digits.length > 10 ? 7 : 6;
      let text = digits && `(${digits.slice(0, 2)}`;
      if (digits.length > 2) text += `) ${digits.slice(2, split)}`;
      if (digits.length > split) text += `-${digits.slice(split)}`;
      return text;
    },
    cref(value) {
      const [, number, letters] = value
        .toUpperCase()
        .replace(/[^A-Z0-9]/g, '')
        .match(/^[A-Z]*(\d{0,6})\d*([A-Z]{0,3})/);
      let text = number;
      if (letters) text += `-${letters[0]}`;
      if (letters.length > 1) text += `/${letters.slice(1)}`;
      return text;
    },
    zip(value) {
      const digits = value.replace(/\D/g, '').slice(0, 8);
      return digits.length > 5 ? `${digits.slice(0, 5)}-${digits.slice(5)}` : digits;
    },
  };

  const countChars = (text) => text.replace(/[^a-z0-9]/gi, '').length;

  document.querySelectorAll('[data-mask]').forEach((input) => {
    input.addEventListener('input', () => {
      const text = masks[input.dataset.mask](input.value);
      if (text === input.value) return;

      const caret = input.selectionStart;
      const atEnd = caret === input.value.length;
      const typed = countChars(input.value.slice(0, caret));
      input.value = text;
      if (atEnd) return;

      // Ao corrigir no meio, mantém o cursor depois do mesmo caractere.
      let position = 0;
      while (position < text.length && countChars(text.slice(0, position)) < typed) {
        position += 1;
      }
      input.setSelectionRange(position, position);
    });
  });
})();
