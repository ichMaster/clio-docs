import {
  defaultValueCtx,
  Editor,
  editorViewOptionsCtx,
  remarkStringifyOptionsCtx,
  rootCtx,
} from '@milkdown/kit/core';
import type { MilkdownPlugin } from '@milkdown/kit/ctx';
import { clipboard } from '@milkdown/kit/plugin/clipboard';
import { frontmatter } from '@milkdown/kit/plugin/frontmatter';
import { history } from '@milkdown/kit/plugin/history';
import { trailing } from '@milkdown/kit/plugin/trailing';
import { commonmark, remarkPreserveEmptyLinePlugin } from '@milkdown/kit/preset/commonmark';
import { gfm, remarkGFMPlugin } from '@milkdown/kit/preset/gfm';

import { frontMatterCheck } from './frontMatter';

/** Milkdown with the settings that keep Markdown as it was typed (ARCHITECTURE.md). */
export function milkdown(root: HTMLElement, text: string, plugins: MilkdownPlugin[] = []): Editor {
  return (
    Editor.make()
      .config((ctx) => {
        ctx.set(rootCtx, root);
        ctx.set(defaultValueCtx, text);
        ctx.set(remarkGFMPlugin.options.key, { tablePipeAlign: false });
        ctx.update(remarkStringifyOptionsCtx, (options) => ({
          ...options,
          handlers: {
            ...options.handlers,
            // `[[document]]` stays as typed instead of becoming `\[\[document]]`.
            text: (node, _parent, state, info) =>
              state.safe(node.value, info).replaceAll('\\[\\[', '[['),
          },
        }));
        ctx.update(editorViewOptionsCtx, (options) => ({
          ...options,
          attributes: { spellcheck: 'true' },
        }));
      })
      // Without the filter an empty paragraph would be written as `<br />`.
      .use(commonmark.filter((plugin) => !remarkPreserveEmptyLinePlugin.includes(plugin)))
      .use(gfm)
      .use(frontmatter)
      .use(frontMatterCheck)
      .use(history)
      .use(clipboard)
      .use(trailing)
      .use(plugins)
  );
}
