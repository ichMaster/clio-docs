import { h } from '../dom';

/** What was typed and not sent yet. A page that is made anew, for example after signing in, has it. */
const unsent = new Map<string, string>();

/** A field for a comment or a reply. Enter sends it, Shift and Enter begin a new line. */
export class TextField {
  readonly element: HTMLTextAreaElement;

  /** `name` tells this field from all others in the library. */
  constructor(
    private readonly name: string,
    attributes: Record<string, string>,
    send: () => void,
  ) {
    this.element = h('textarea', { rows: '1', ...attributes });
    this.element.value = unsent.get(name) ?? '';
    this.element.addEventListener('input', () => {
      if (this.element.value === '') unsent.delete(name);
      else unsent.set(name, this.element.value);
    });
    this.element.addEventListener('keydown', (event) => {
      // While a word is being composed Enter belongs to the keyboard. A touch keyboard has no
      // Shift and Enter, so there Enter always begins a new line.
      if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
      if (matchMedia('(pointer: coarse)').matches) return;
      event.preventDefault();
      send();
    });
  }

  get text(): string {
    return this.element.value.trim();
  }

  clear(): void {
    this.element.value = '';
    unsent.delete(this.name);
  }
}
