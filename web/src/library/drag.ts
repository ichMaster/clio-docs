import type { Kind } from '../api';

interface Dragged {
  kind: Kind;
  id: number;
}

const TYPE = 'application/x-clio-item';
let dragged: HTMLElement | undefined;

export function isDragging(): boolean {
  return dragged !== undefined;
}

/** Let the user drag an item. "Move to…" does the same without dragging. */
export function draggable(element: HTMLElement, item: Dragged): void {
  element.draggable = true;
  element.addEventListener('dragstart', (event) => {
    event.stopPropagation();
    dragged = element;
    event.dataTransfer?.setData(TYPE, JSON.stringify(item));
    if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
  });
  element.addEventListener('dragend', () => (dragged = undefined));
}

/** Let the user drop an item on a folder; `null` is the top level. */
export function dropTarget(element: HTMLElement, onDrop: (item: Dragged) => void): void {
  const isItem = (event: DragEvent) => event.dataTransfer?.types.includes(TYPE) ?? false;
  element.addEventListener('dragover', (event) => {
    if (!isItem(event)) return;
    event.preventDefault();
    element.classList.add('drop');
  });
  element.addEventListener('dragleave', () => element.classList.remove('drop'));
  element.addEventListener('drop', (event) => {
    element.classList.remove('drop');
    if (!isItem(event)) return;
    event.preventDefault();
    onDrop(JSON.parse(event.dataTransfer?.getData(TYPE) ?? '') as Dragged);
  });
}
