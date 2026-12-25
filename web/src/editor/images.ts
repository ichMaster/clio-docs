import { imageSchema } from '@milkdown/kit/preset/commonmark';
import { $view } from '@milkdown/kit/utils';

import { imageText } from '../diff/render';
import { h } from '../dom';

/** Show the address instead of the image: loading it would tell another site who reads what. */
export const images = $view(imageSchema.node, () => (node) => {
  const { alt, src } = node.attrs as { alt: string; src: string };
  return { dom: h('span', { class: 'image' }, imageText(alt, src)) };
});
