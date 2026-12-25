import { $remark } from '@milkdown/kit/utils';
import type { Nodes, Table } from 'mdast';

/**
 * Give every row of a table as many cells as the longest one, and a table at least one row.
 *
 * Markdown allows short rows, the editor does not. Its table plugin would add the cells later, some
 * of them at the wrong end of a row, and then the document would not be the one of the text.
 */
function fillTables(node: Nodes): void {
  if (node.type === 'table') fill(node);
  else if ('children' in node) node.children.forEach(fillTables);
}

function fill(table: Table): void {
  if (table.children.length === 1) table.children.push({ type: 'tableRow', children: [] });
  const width = Math.max(...table.children.map(({ children }) => children.length));
  for (const { children } of table.children) {
    while (children.length < width) children.push({ type: 'tableCell', children: [] });
  }
}

export const fullTables = $remark('fullTables', () => () => fillTables);
