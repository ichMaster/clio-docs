import { describe, expect, test } from 'vitest';

import { readAddress } from '../src/address';
import type { Tree } from '../src/api';
import { nameOfFile, nameOfText, readMarkdown } from '../src/library/importing';
import { allFolders, contents, countDocuments, pathTo, placesFor } from '../src/library/tree';

const folder = (id: number, name: string, parent_id: number | null) => ({ id, name, parent_id });
const document = (id: number, name: string, folder_id: number | null) => ({
  id,
  name,
  folder_id,
  version_created_at: '',
  version_author: null,
  open_comments: 0,
  waiting_proposals: 0,
});

const tree: Tree = {
  folders: [
    folder(1, 'b', null),
    folder(2, 'Part 10', 1),
    folder(3, 'part 9', 1),
    folder(4, 'A', null),
  ],
  documents: [document(1, 'я', 2), document(2, 'Б', 2), document(3, 'top', null)],
};

describe('the folder tree', () => {
  test('is sorted by name, with numbers by value and without regard to case', () => {
    expect(allFolders(tree).map(({ name, depth }) => [name, depth])).toEqual([
      ['A', 0],
      ['b', 0],
      ['part 9', 1],
      ['Part 10', 1],
    ]);
    expect(contents(tree, 2).documents.map(({ name }) => name)).toEqual(['Б', 'я']);
  });

  test('finds the way to a folder and counts what is inside', () => {
    expect(pathTo(tree, 2).map(({ name }) => name)).toEqual(['b', 'Part 10']);
    expect(pathTo(tree, null)).toEqual([]);
    expect([1, 2, 3].map((id) => countDocuments(tree, id))).toEqual([2, 2, 0]);
  });

  test('offers every place except the folder itself and those inside it', () => {
    const names = (kind: 'folder' | 'document', id: number) =>
      placesFor(tree, kind, id).map((place) => place.id);
    expect(names('folder', 1)).toEqual([null, 4]);
    expect(names('document', 1)).toEqual([null, 4, 1, 3, 2]);
  });
});

describe('import', () => {
  test.each([
    ['Notes.md', 'Notes'],
    ['план.v2.MARKDOWN', 'план.v2'],
    ['.md', 'Untitled'],
    ['README', 'README'],
  ])('%s becomes "%s"', (file, name) => expect(nameOfFile(file)).toBe(name));

  test.each([
    ['text\n\n# The *title* #\n', 'The *title*'],
    ['\n\n  first line\nsecond', 'first line'],
    ['', 'Untitled'],
  ])('the name for %j', (text, name) => expect(nameOfText(text)).toBe(name));

  test('D0.2.3 the text of a file keeps its byte order mark and line ends', async () => {
    const text = '\ufeffone\r\ntwo\n';
    expect(await readMarkdown(new File([text], 'a.md'))).toBe(text);
  });

  test('a file that is not UTF-8 is refused', async () => {
    const file = new File([new Uint8Array([0xff, 0xfe, 0x41])], 'a.md');
    await expect(readMarkdown(file)).rejects.toThrow('not a UTF-8 text file');
  });
});

test.each([
  ['/', { page: 'library', folder: null }],
  ['/f/3', { page: 'library', folder: 3 }],
  ['/d/12', { page: 'document', document: 12 }],
  ['/d/12/history', { page: 'history', document: 12 }],
  ['/trash', { page: 'trash' }],
  ['/proposals', { page: 'proposals' }],
  ['/proposals/7', { page: 'proposal', proposal: 7 }],
  ['/settings', { page: 'settings' }],
  ['/f/3/history', { page: 'library', folder: null }],
  ['/nothing', { page: 'library', folder: null }],
])('the address %s', (path, address) => expect(readAddress(path)).toEqual(address));
