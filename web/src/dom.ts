type Attribute = string | boolean | ((event: Event) => void);

/** Make an element. Children are nodes or text, never HTML, so no text can become markup. */
export function h<Tag extends keyof HTMLElementTagNameMap>(
  tag: Tag,
  attributes: Record<string, Attribute> = {},
  ...children: (Node | string)[]
): HTMLElementTagNameMap[Tag] {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (typeof value === 'function') element.addEventListener(name.replace(/^on/, ''), value);
    else if (typeof value === 'boolean') element.toggleAttribute(name, value);
    else element.setAttribute(name, value);
  }
  element.append(...children);
  return element;
}

/** Make elements anew without taking the focus from the one that the user is on. */
export function keepFocus(place: HTMLElement, action: () => void): void {
  const active = document.activeElement;
  const focused = active !== place && place.contains(active) ? active : null;
  const name = focused && nameOf(focused);
  action();
  if (!focused || focused.isConnected) return;
  [...place.querySelectorAll<HTMLElement>('a, button, summary')]
    .find((element) => nameOf(element) === name)
    ?.focus({ preventScroll: true });
}

function nameOf(element: Element): string {
  const name = element.getAttribute('href') ?? element.getAttribute('aria-label');
  return `${element.tagName} ${name ?? element.textContent}`;
}
