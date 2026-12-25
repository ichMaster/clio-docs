import { h } from '../dom';

/**
 * Put a text field in the place of a name. Enter and leaving the field save, Escape does not.
 * An empty or unchanged name changes nothing.
 */
export function renameInPlace(
  place: HTMLElement,
  name: string,
  save: (name: string) => Promise<unknown>,
): void {
  const field = h('input', {
    type: 'text',
    class: 'rename',
    value: name,
    maxlength: '200',
    autocomplete: 'off',
    'aria-label': `New name for ${name}`,
  });
  let isOpen = true;

  function close(newName: string): void {
    if (!isOpen) return;
    isOpen = false;
    field.replaceWith(place);
    if (newName !== '' && newName !== name) void save(newName);
  }

  field.addEventListener('keydown', (event) => {
    // While a word is being composed, for example on a phone, Enter belongs to the keyboard.
    if (event.isComposing) return;
    if (event.key === 'Enter') close(field.value.trim());
    if (event.key === 'Escape') close('');
  });
  field.addEventListener('blur', () => close(field.value.trim()));
  place.replaceWith(field);
  field.focus();
  field.select();
}
