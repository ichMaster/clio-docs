import { type Editor, editorViewCtx } from '@milkdown/kit/core';
import { Plugin } from '@milkdown/kit/prose/state';
import { $prose } from '@milkdown/kit/utils';

import { h } from '../dom';
import { clicks } from './clicks';
import { images } from './images';
import { MarkdownSource } from './markdown';
import { milkdown } from './milkdown';

/** An editor with one text in it. */
export interface OpenEditor {
  element: HTMLElement;
  /** The Markdown as it is now. */
  text(): string;
  focus(): void;
  close(): void;
}

/** Open a text for editing. `edited` is called after every change of the document. */
export async function openEditor(text: string, edited: () => void): Promise<OpenEditor> {
  const element = h('div', { class: 'markdown' });
  const changes = $prose(
    () =>
      new Plugin({
        view: () => ({
          update(view, before) {
            if (!before.doc.eq(view.state.doc)) edited();
          },
        }),
      }),
  );
  const editor: Editor = await milkdown(element, text, [images, clicks, changes]).create();
  const source = new MarkdownSource(editor.ctx, text);
  return {
    element,
    text: () => source.text(),
    focus: () => editor.ctx.get(editorViewCtx).focus(),
    close: () => void editor.destroy(),
  };
}
