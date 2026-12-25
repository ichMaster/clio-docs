import { Plugin } from '@milkdown/kit/prose/state';
import { $prose } from '@milkdown/kit/utils';

import { isWebAddress } from '../diff/render';

/** Cmd or Ctrl with a click opens a link; a click on the box of a task ticks it. */
export const clicks = $prose(
  () =>
    new Plugin({
      props: {
        handleDOMEvents: {
          click(view, event) {
            const target = event.target as HTMLElement;
            const link = target.closest('a');
            if (link) {
              // The browser must not follow the link: a click only places the cursor.
              event.preventDefault();
              const address = link.getAttribute('href') ?? '';
              if ((event.metaKey || event.ctrlKey) && isWebAddress(address)) {
                window.open(address, '_blank', 'noopener,noreferrer');
              }
              return false;
            }
            // The box is drawn in the padding of the item, so the item itself is the target.
            if (!target.matches('li[data-item-type="task"]')) return false;
            const position = view.posAtDOM(target, 0) - 1;
            const item = view.state.doc.nodeAt(position);
            if (!item || typeof item.attrs.checked !== 'boolean') return false;
            view.dispatch(view.state.tr.setNodeAttribute(position, 'checked', !item.attrs.checked));
            return true;
          },
        },
      },
    }),
);
