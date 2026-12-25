import type { Definition, Nodes, Parents, PhrasingContent, Root, Table } from 'mdast';
import remarkFrontmatter from 'remark-frontmatter';
import remarkGfm from 'remark-gfm';
import remarkParse from 'remark-parse';
import { unified } from 'unified';

import { h } from '../dom';
import { onlyRealFrontMatter } from '../editor/frontMatter';

const parser = unified()
  .use(remarkParse)
  .use(remarkGfm)
  .use(remarkFrontmatter, 'yaml')
  .use(onlyRealFrontMatter);

/** The structure of a Markdown text, as Milkdown reads it. */
export function parse(text: string): Root {
  return parser.parse(text);
}

/** The targets of reference links: `[1]: https://example.com`. */
export type Definitions = Map<string, Definition>;

export function definitionsOf(root: Root): Definitions {
  const definitions: Definitions = new Map();
  const visit = (node: Nodes): void => {
    // The first one counts when a name is defined twice.
    if (node.type === 'definition' && !definitions.has(node.identifier)) {
      definitions.set(node.identifier, node);
    }
    if ('children' in node) node.children.forEach(visit);
  };
  visit(root);
  return definitions;
}

interface Mark {
  tag: 'em' | 'strong' | 's' | 'code' | 'a' | 'sup' | 'span';
  /** The address of a link. */
  address?: string;
}

/** A word, a space or a sign, with the marks around it, from the outside in. */
export interface Token {
  text: string;
  marks: Mark[];
}

const WORDS = /[\p{L}\p{N}\p{M}_]+|\s+|[^]/gu;

/** The text of a paragraph, a heading or a table cell in pieces that can be compared. */
export function tokensOf(nodes: PhrasingContent[], definitions: Definitions): Token[] {
  const result: Token[] = [];
  const words = (text: string, marks: Mark[]) => {
    for (const word of text.match(WORDS) ?? []) result.push({ text: word, marks });
  };
  const visit = (node: PhrasingContent, marks: Mark[]): void => {
    const inside = (mark: Mark) => {
      if ('children' in node) for (const child of node.children) visit(child, [...marks, mark]);
    };
    switch (node.type) {
      case 'text':
        return words(node.value.replace(/\s*\n\s*/g, ' '), marks);
      case 'emphasis':
        return inside({ tag: 'em' });
      case 'strong':
        return inside({ tag: 'strong' });
      case 'delete':
        return inside({ tag: 's' });
      case 'inlineCode':
        return words(node.value, [...marks, { tag: 'code' }]);
      case 'html':
        return words(node.value, marks);
      case 'break':
        result.push({ text: '\n', marks });
        return;
      case 'link':
        return inside({ tag: 'a', address: node.url });
      case 'linkReference':
        return inside({ tag: 'a', address: definitions.get(node.identifier)?.url ?? '' });
      // Images are not loaded: the address could tell another site who reads the document.
      case 'image':
        return words(imageText(node.alt, node.url), [...marks, { tag: 'span' }]);
      case 'imageReference': {
        const address = definitions.get(node.identifier)?.url ?? '';
        return words(imageText(node.alt, address), [...marks, { tag: 'span' }]);
      }
      case 'footnoteReference':
        result.push({ text: node.label ?? node.identifier, marks: [...marks, { tag: 'sup' }] });
    }
  };
  for (const node of nodes) visit(node, []);
  return result;
}

export function imageText(alt: string | null | undefined, address: string): string {
  return `Image: ${alt ? `${alt} ` : ''}(${address})`;
}

/** Only these open outside of Clio Docs. A link to a script is shown as text. */
export function isWebAddress(address: string): boolean {
  return /^(?:https?|mailto):/i.test(address);
}

/** Put pieces of text together again. With `isChange` the address of a link is written out. */
export function inline(tokens: Token[], isChange = false, depth = 0): (Node | string)[] {
  const result: (Node | string)[] = [];
  for (let start = 0; start < tokens.length;) {
    const mark = tokens[start]?.marks[depth];
    let end = start + 1;
    while (end < tokens.length && sameMark(tokens[end]?.marks[depth], mark)) end++;
    const group = tokens.slice(start, end);
    start = end;
    if (!mark) {
      const lines = group
        .map(({ text }) => text)
        .join('')
        .split('\n');
      result.push(...lines.flatMap((line, i) => (i === 0 ? [line] : [h('br'), line])));
      continue;
    }
    const content = inline(group, isChange, depth + 1);
    result.push(element(mark, content));
    if (isChange && mark.tag === 'a') {
      result.push(h('span', { class: 'address' }, ` (${mark.address ?? ''})`));
    }
  }
  return result;
}

function element({ tag, address = '' }: Mark, content: (Node | string)[]): Node {
  if (tag === 'span') return h('span', { class: 'image' }, ...content);
  if (tag !== 'a') return h(tag, {}, ...content);
  if (!isWebAddress(address)) return h('span', { class: 'link', title: address }, ...content);
  return h('a', { href: address, target: '_blank', rel: 'noopener noreferrer' }, ...content);
}

export function sameMark(a: Mark | undefined, b: Mark | undefined): boolean {
  return a?.tag === b?.tag && a?.address === b?.address;
}

/** Show a block as it is. Everything becomes elements and text, never HTML from the document. */
export function render(node: Nodes, definitions: Definitions, isChange = false): HTMLElement {
  const text = (nodes: PhrasingContent[]) => inline(tokensOf(nodes, definitions), isChange);
  const blocks = ({ children }: Parents) =>
    children.map((child) => render(child, definitions, isChange));
  switch (node.type) {
    case 'paragraph':
      return h('p', {}, ...text(node.children));
    case 'heading':
      return h(`h${node.depth}`, {}, ...text(node.children));
    case 'table':
      return tableOf(
        node,
        node.children.map((row) =>
          h(
            'tr',
            {},
            ...row.children.map((cell) => {
              const tag = row === node.children[0] ? 'th' : 'td';
              return h(tag, {}, ...text(cell.children));
            }),
          ),
        ),
      );
    case 'code':
    case 'yaml':
    case 'html':
    case 'definition':
      return h('pre', {}, h('code', {}, sourceOf(node)));
    case 'thematicBreak':
      return h('hr');
    default:
      return 'children' in node ? container(node, blocks(node)) : h('p');
  }
}

/** The element for a block that holds other blocks. */
export function container(node: Nodes, content: Node[]): HTMLElement {
  switch (node.type) {
    case 'list': {
      if (!node.ordered) return h('ul', {}, ...content);
      return h('ol', { start: String(node.start ?? 1) }, ...content);
    }
    case 'listItem': {
      if (typeof node.checked !== 'boolean') return h('li', {}, ...content);
      return h('li', taskAttributes(node.checked), ...content);
    }
    case 'footnoteDefinition':
      return h('dl', {}, h('dt', {}, node.label ?? node.identifier), h('dd', {}, ...content));
    default:
      return h('blockquote', {}, ...content);
  }
}

// The same attributes as in Milkdown, so that the same styles apply.
const taskAttributes = (isChecked: boolean) => ({
  'data-item-type': 'task',
  'data-checked': String(isChecked),
});

export function tableOf({ align }: Table, rows: HTMLElement[]): HTMLElement {
  const table = h('table', {}, h('tbody', {}, ...rows));
  for (const row of rows) {
    [...row.children].forEach((cell, i) => {
      if (align?.[i]) (cell as HTMLElement).style.textAlign = align[i];
    });
  }
  return table;
}

/** What is shown of a block whose text is not Markdown. */
export function sourceOf(node: Nodes): string {
  if (node.type === 'definition') {
    const title = node.title ? ` "${node.title}"` : '';
    return `[${node.label ?? node.identifier}]: ${node.url}${title}`;
  }
  return 'value' in node ? node.value : '';
}
