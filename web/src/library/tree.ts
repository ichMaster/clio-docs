import type { DocumentItem, Folder, Kind, Tree } from '../api';

const collator = new Intl.Collator('en', { numeric: true, sensitivity: 'base' });
const byName = (a: { name: string }, b: { name: string }) => collator.compare(a.name, b.name);

/** What is directly in a folder, sorted by name. `null` is the top level. */
export function contents(
  tree: Tree,
  folder: number | null,
): { folders: Folder[]; documents: DocumentItem[] } {
  return {
    folders: tree.folders.filter((item) => item.parent_id === folder).sort(byName),
    documents: tree.documents.filter((item) => item.folder_id === folder).sort(byName),
  };
}

/** The folder and everything it is in, the outermost first. */
export function pathTo(tree: Tree, folder: number | null): Folder[] {
  const item = tree.folders.find(({ id }) => id === folder);
  return item ? [...pathTo(tree, item.parent_id), item] : [];
}

export interface Place {
  id: number | null;
  name: string;
  depth: number;
}

/** All folders in the order of the sidebar, each below the one it is in. */
export function allFolders(tree: Tree, inside: number | null = null, depth = 0): Place[] {
  return contents(tree, inside).folders.flatMap(({ id, name }) => [
    { id, name, depth },
    ...allFolders(tree, id, depth + 1),
  ]);
}

export function countDocuments(tree: Tree, folder: number): number {
  const { folders, documents } = contents(tree, folder);
  return folders.reduce((sum, { id }) => sum + countDocuments(tree, id), documents.length);
}

/** Where an item can be moved: the top level and every folder except itself and those inside it. */
export function placesFor(tree: Tree, kind: Kind, id: number): Place[] {
  const isAllowed = (folder: number | null) =>
    kind === 'document' || !pathTo(tree, folder).some((item) => item.id === id);
  const folders = allFolders(tree).filter((place) => isAllowed(place.id));
  return [
    { id: null, name: 'Library (top level)', depth: 0 },
    ...folders.map((place) => ({ ...place, depth: place.depth + 1 })),
  ];
}
