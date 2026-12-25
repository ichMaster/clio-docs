import { Plugin, PluginKey } from '@milkdown/kit/prose/state';
import { type Decoration, DecorationSet, type EditorView } from '@milkdown/kit/prose/view';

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

/** Places at the beginning of blocks, by name. They move with the text. */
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
        return new Map([...places].map(([name, at]) => [name, transaction.mapping.map(at)]));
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
