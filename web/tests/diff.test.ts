// @vitest-environment jsdom
import { readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';

import { describe, expect, test } from 'vitest';

import { compare } from '../src/diff/compare';
import { diffView } from '../src/diff/view';

/** The changed blocks as HTML, without the attributes that only matter for the looks. */
function changes(before: string, after: string): string[] {
  return compare(before, after)
    .filter(({ isChanged }) => isChanged)
    .map((change) =>
      change
        .formatted()
        .map((element) => element.outerHTML)
        .join('')
        .replace(/ (?:class|target|rel)="[^"]*"/g, ''),
    );
}

describe('a changed block', () => {
  test.each([
    [
      'words of a paragraph',
      'It looks like a prompt, and has two states.',
      'It looks like a prompt and can hold replies.',
      '<p>It looks like a prompt<del>,</del> and <del>has two states</del>' +
        '<ins>can hold replies</ins>.</p>',
    ],
    ['a new paragraph', 'one', 'one\n\ntwo', '<ins><p>two</p></ins>'],
    ['a removed paragraph', 'one\n\ntwo', 'two', '<del><p>one</p></del>'],
    [
      'a text with little in common',
      'One text about dogs and cats.',
      'Completely different words here now.',
      '<p><del>One text about dogs and cats.</del><ins>Completely different words here now.</ins></p>',
    ],
    [
      'a mark on the same words',
      'a very important word here',
      'a very **important** word here',
      '<p>a very <del>important</del><ins><strong>important</strong></ins> word here</p>',
    ],
    ['the level of a heading', '# T', '## T', '<del><h1>T</h1></del><ins><h2>T</h2></ins>'],
    [
      'the address of a link',
      'See [the site](https://a.example) for more.',
      'See [the site](https://b.example) for more.',
      '<p>See <del><a href="https://a.example">the site</a><span> (https://a.example)</span></del>' +
        '<ins><a href="https://b.example">the site</a><span> (https://b.example)</span></ins>' +
        ' for more.</p>',
    ],
    [
      'an item of a nested list',
      '- a\n  - b one two\n- c',
      '- a\n  - b one three\n- c\n- d',
      '<ul><li><p>a</p><ul><li><p>b one <del>two</del><ins>three</ins></p></li></ul></li>' +
        '<li><p>c</p></li><li><ins><p>d</p></ins></li></ul>',
    ],
    [
      'a task',
      '- [ ] do it\n- [ ] rest',
      '- [x] do it\n- [ ] rest',
      '<ul><li data-item-type="task" data-checked="false"><del><p>do it</p></del></li>' +
        '<li data-item-type="task" data-checked="true"><ins><p>do it</p></ins></li>' +
        '<li data-item-type="task" data-checked="false"><p>rest</p></li></ul>',
    ],
    [
      'a cell and a row of a table',
      '| a | b |\n|---|---|\n| 1 | one two |\n| 2 | x |',
      '| a | b |\n|---|---|\n| 1 | one three |\n| 2 | x |\n| 3 | y |',
      '<table><tbody><tr><th>a</th><th>b</th></tr>' +
        '<tr><td>1</td><td>one <del>two</del><ins>three</ins></td></tr>' +
        '<tr><td>2</td><td>x</td></tr>' +
        '<tr><td><ins>3</ins></td><td><ins>y</ins></td></tr></tbody></table>',
    ],
    [
      'cells that a row lost or got',
      '| a | b |\n|---|---|\n| one two | gone |\n| three |',
      '| a | b |\n|---|---|\n| one two |\n| three | new |',
      '<table><tbody><tr><th>a</th><th>b</th></tr>' +
        '<tr><td>one two</td><td><del>gone</del></td></tr>' +
        '<tr><td>three</td><td><ins>new</ins></td></tr></tbody></table>',
    ],
    [
      'a line of code',
      '```js\na\nb\n```',
      '```js\na\nc\n```',
      '<pre><code>a\n<del>b\n</del><ins>c\n</ins></code></pre>',
    ],
    [
      'a link definition',
      '[a][1]\n\n[1]: https://a.example',
      '[a][1]\n\n[1]: https://b.example',
      '<pre><code><del>[1]: https://a.example\n</del><ins>[1]: https://b.example\n</ins></code></pre>',
    ],
  ])('shows %s', (_name, before, after, expected) => {
    expect(changes(before, after)).toEqual([expected]);
  });

  test('of another kind is replaced', () => {
    expect(changes('text', '- text')).toEqual([
      '<del><p>text</p></del><ins><ul><li><p>text</p></li></ul></ins>',
    ]);
  });

  test('never becomes HTML, and a script is no address of a link', () => {
    const [html] = changes(
      '',
      '<img src=x onerror=alert(1)>\n\n[a](javascript:alert(1)) ![b](//c)',
    );
    const view = document.createElement('div');
    view.append(
      ...compare('', '<b>x</b> [a](javascript:x) ![b](//c)').flatMap((c) => c.formatted()),
    );
    expect(html).toContain('&lt;img');
    expect(view.querySelector('a, img, b')).toBeNull();
    expect(view.textContent).toBe('<b>x</b> a (javascript:x) Image: b (//c)');
  });
});

const samples = path.resolve(import.meta.dirname, '../../samples');
const files = readdirSync(samples).filter((file) => file.endsWith('.md'));

test.each(files)('%s is shown as unchanged, removed and added', (file) => {
  const text = readFileSync(path.join(samples, file), 'utf8');
  expect(compare(text, text).filter(({ isChanged }) => isChanged)).toEqual([]);
  const marked = (html: string[]) => html.every((one) => /^(?:<(?:ins|del)>|<pre>)/.test(one));
  expect(marked(changes(text, ''))).toBe(true);
  expect(marked(changes('', text))).toBe(true);
});

describe('the view', () => {
  const names = { before: 'version 1', after: 'version 2' };
  const blocks = Array.from({ length: 10 }, (_, i) => `Block ${i}.`);
  const view = (before: string, after: string) => diffView(before, after, names);

  test('hides the blocks far from a change until they are asked for', () => {
    const changed = blocks.with(5, 'Block 5 is new.');
    const element = view(blocks.join('\n\n'), changed.join('\n\n'));
    const texts = () => [...element.querySelectorAll('.markdown > *')].map((e) => e.textContent);
    expect(texts()).toEqual([
      'Show 4 more unchanged blocks',
      'Block 4.',
      'Block 5 is new.',
      'Block 6.',
      'Show 3 more unchanged blocks',
    ]);
    element.querySelector<HTMLElement>('.more')?.click();
    expect(texts()).toHaveLength(8);
  });

  test('changes to Markdown', () => {
    const element = view('- a\n- b', '- a\n- c');
    const [, inMarkdown] = element.querySelectorAll<HTMLElement>('.switch button');
    inMarkdown?.click();
    expect(inMarkdown?.getAttribute('aria-pressed')).toBe('true');
    expect(element.querySelector('del')?.textContent).toBe('Struck out');
    expect(element.querySelector('.markdown')?.innerHTML).toBe(
      '<pre><code>- a\n<del>- b\n</del><ins>- c\n</ins></code></pre>',
    );

    // The choice counts for the next comparison too.
    const next = view('- a', '- b');
    expect(next.querySelector('.markdown pre')).not.toBeNull();
    next.querySelector<HTMLElement>('.switch button')?.click();
    expect(next.querySelector('.markdown pre')).toBeNull();
  });

  test('says when a block only looks the same', () => {
    expect(view('* a', '- a').querySelector('.note')?.textContent).toContain('looks the same');
    expect(view('a\n\nb', 'a\r\n\r\nb').textContent).toContain('Only empty lines or line ends');
    expect(view('a', 'a').textContent).toContain('The two texts are the same');
  });
});
