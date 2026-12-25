import { api, type Kind, type Tree } from '../api';
import type { App } from '../app';
import { pathOf } from '../address';
import { askName, askPlace, confirm } from './dialogs';
import { countDocuments } from './tree';

export function documents(count: number): string {
  return count === 1 ? '1 document' : `${count} documents`;
}

/** Ask for a name, create a document and open it. */
export async function newDocument(app: App, folder: number | null): Promise<void> {
  const name = await askName('New document', 'Create');
  if (name === undefined) return;
  await app.attempt(async () => {
    const { id } = await api.createDocument(name, folder);
    app.go(pathOf.document(id));
  });
}

export async function newFolder(app: App, parent: number | null): Promise<void> {
  const name = await askName('New folder', 'Create');
  if (name === undefined) return;
  await app.attempt(async () => {
    await api.createFolder(name, parent);
    await app.refresh();
  });
}

interface Item {
  id: number;
  name: string;
}

export async function rename(app: App, kind: Kind, id: number, name: string): Promise<void> {
  await app.attempt(async () => {
    await api.rename(kind, id, name);
    await app.refresh();
  });
}

export async function moveTo(app: App, kind: Kind, item: Item): Promise<void> {
  const place = await askPlace(app.tree, kind, item, placeOf(app.tree, kind, item.id));
  if (place) await move(app, kind, item.id, place.folder);
}

export async function move(app: App, kind: Kind, id: number, to: number | null): Promise<void> {
  if (placeOf(app.tree, kind, id) === to) return;
  await app.attempt(async () => {
    await api.move(kind, id, to);
    await app.refresh();
  });
}

/** Move to the trash. Only a folder is asked about first: it can hold many documents. */
export async function moveToTrash(app: App, kind: Kind, item: Item, next?: string): Promise<void> {
  if (kind === 'folder') {
    const count = countDocuments(app.tree, item.id);
    const isConfirmed = await confirm(
      `Move “${item.name}” to the trash?`,
      `The folder contains ${count === 0 ? 'no documents' : documents(count)}. ` +
        'You can return it from the trash for 30 days.',
      'Move to trash',
    );
    if (!isConfirmed) return;
  }
  await app.attempt(async () => {
    await api.delete(kind, item.id);
    if (kind === 'document') app.savers.forget(item.id);
    if (next === undefined) await app.refresh();
    else app.go(next);
  });
}

function placeOf(tree: Tree, kind: Kind, id: number): number | null {
  return kind === 'folder'
    ? (tree.folders.find((folder) => folder.id === id)?.parent_id ?? null)
    : (tree.documents.find((document) => document.id === id)?.folder_id ?? null);
}
