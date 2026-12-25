import { Plugin, PluginKey, type Transaction } from '@milkdown/kit/prose/state';
import { type Decoration, DecorationSet, type EditorView } from '@milkdown/kit/prose/view';

import { REMOVED } from './exchange';

/** Something shown in the editor that is not part of the text. It moves with the text. */
export class Layer {
  private readonly key = new PluginKey<DecorationSet>();

  readonly plugin = new Plugin<DecorationSet>({
    key: this.key,
    state: {
      init: () => DecorationSet.empty,
      apply: (transaction, shown) => {
        const next = transaction.getMeta(this.key) as Decoration[] | undefined;
        if (next) return DecorationSet.create(transaction.doc, next);
        return shown.map(transaction.mapping, transaction.doc);
      },
    },
    props: { decorations: (state) => this.key.getState(state) },
  });

  shown(view: EditorView): Decoration[] {
    return this.key.getState(view.state)?.find() ?? [];
  }

  show(view: EditorView, decorations: Decoration[]): void {
    view.dispatch(view.state.tr.setMeta(this.key, decorations).setMeta('addToHistory', false));
  }
}

/**
 * Places at the beginning of blocks, by name. They move with the text. A block that is missing in a
 * newer text of the server takes its names with it.
 */
export class Anchors {
  private readonly key = new PluginKey<ReadonlyMap<string, number>>();

  readonly plugin = new Plugin<ReadonlyMap<string, number>>({
    key: this.key,
    state: {
      init: () => new Map(),
      apply: (transaction, places) => {
        const next = transaction.getMeta(this.key) as ReadonlyMap<string, number> | undefined;
        if (next) return next;
        if (!transaction.docChanged) return places;
        const removed = (transaction.getMeta(REMOVED) as number[] | undefined) ?? [];
        const left = [...places].filter(([, at]) => !removed.includes(at));
        return new Map(left.map(([name, at]) => [name, moved(transaction, at)]));
      },
    },
  });

  read(view: EditorView): ReadonlyMap<string, number> {
    return this.key.getState(view.state) ?? new Map();
  }

  put(view: EditorView, places: ReadonlyMap<string, number>): void {
    view.dispatch(view.state.tr.setMeta(this.key, places).setMeta('addToHistory', false));
  }
}

/** Where a block begins after the user's edit. */
function moved({ before, doc, mapping }: Transaction, at: number): number {
  const place = mapping.map(at);
  const [block, now] = [before.nodeAt(at), doc.nodeAt(place)];
  if (!block?.isTextblock || !now?.isTextblock || now.content.size > 0) return place;
  // The Enter key at the beginning of a block makes an empty one before it. The text has moved on.
  const next = place + now.nodeSize;
  return block.content.size > 0 && doc.nodeAt(next)?.content.eq(block.content) ? next : place;
}
