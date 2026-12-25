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

/** Take back what the writer adds to typed text although it is not needed. */
function asTyped(text: string, { before, after }: { before: string; after: string }): string {
  const isStart = /[\n|]$/.test(before);
  const isEnd = /^[\n|]/.test(after);
  return (
    text
      // `[[document]]` instead of `\[\[document]]`
      .replaceAll('\\[\\[', '[[')
      // `https\://`, `www\.` and `me\@example.com` are read as links also with the backslash.
      .replace(/(?<=[ps])\\:(?=\/)/gi, ':')
      .replace(/(?<=www)\\\./gi, '.')
      .replace(/(?<=[\w+.-])\\@(?=[\w.-])/g, '@')
      // A space at the end of a line is typed before the next word. Markdown does not keep it.
      .replace(/[ \t]*(?<!\\)&#(?:x20|x9);(?=\n)|(?<=\n)&#(?:x20|x9);[ \t]*/gi, '')
      .replace(isEnd ? /(?:[ \t]|(?<!\\)&#(?:x20|x9);)+$/i : /$^/, '')
      .replace(isStart ? /^(?:[ \t]|&#(?:x20|x9);)+/i : /$^/, '')
  );
}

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
            text: (node, _parent, state, info) => asTyped(state.safe(node.value, info), info),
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
