import type { Page } from '@playwright/test';

import type { CommentList, DocumentText, Review } from '../src/api';
import {
  Agent,
  ask,
  card,
  comment,
  editor,
  isPhone,
  leave,
  number,
  open,
  read,
  reasons,
  review,
  status,
  type,
} from './document';
import { expect, signIn, test } from './server';

const TEXT = `# Plan

The first paragraph has some words in it.

The second one is about something else.

- one
- two
- three

| Room | Seats |
| ---- | ----: |
| Blue |    10 |
| Red  |    20 |

The end.
`;

const change = (page: Page) => page.locator('.change');

test('UC-4 a comment appears beside its block and moves with it while the user types', async ({
  page,
}) => {
  const id = await open(page, TEXT);
  await comment(page, 3, 'Shorter, please.');
  await expect(card(page, 3)).toContainText('Tiro is working');
  await expect(page.getByRole('button', { name: 'Send to Tiro' })).toBeHidden();

  // A new block above: the number changes at once, long before the text is saved.
  await type(page, 'The first paragraph has some words in it.', '\nSomething new.');
  await expect(status(page)).toHaveText('Saved');
  await expect(card(page, 4)).toContainText('Shorter, please.');
  const second = await editor(page).getByText('The second one').boundingBox();
  const place = await card(page, 4).boundingBox();
  if (!second || !place) throw new Error('not visible');
  const expected = isPhone(page) || place.x < second.x + second.width ? second.height + 10 : 0;
  expect(Math.abs(place.y - second.y - expected)).toBeLessThan(2);

  // A split block: the comment stays on the first part.
  await type(page, 'The second one is about something else.', '');
  for (let i = 0; i < ' is about something else.'.length; i++) {
    await page.keyboard.press('ArrowLeft');
  }
  await page.keyboard.press('Enter');
  await expect(status(page)).toHaveText('Saved');
  await expect(card(page, 4)).toContainText('Shorter, please.');
  await page.reload();
  await expect(card(page, 4)).toContainText('Shorter, please.');
  // The page that was left can have sent its last text while it was closing.
  const anchor = async () => {
    const { comments } = await ask<CommentList>(page, 'GET', `/api/documents/${id}/comments`);
    return [comments[0]?.block_index, comments[0]?.block_text];
  };
  await expect.poll(anchor).toEqual([4, 'The second one']);
});

test('UC-4 a comment on text that was typed just now is sent with this text', async ({ page }) => {
  const id = await open(page, TEXT);
  await type(page, 'The end.', ' Really');
  await comment(page, 6, 'Is it?');
  expect((await read(page, id)).text).toContain('The end. Really\n');
  expect(await reasons(page, id)).toEqual(['imported', 'before_comment']);
});

test('D0.3.9 a new proposal appears within two seconds without a reload', async ({ page }) => {
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 2, 'Shorter, please.');
  await agent.propose(id, 2, 'The first paragraph.', { comment_id, note: 'Done.' });
  await expect(card(page, 2)).toContainText('Proposal ready', { timeout: 2_000 });
  await expect(card(page, 2)).toContainText('Claude Code: Done.');
  const waiting = page.getByRole('navigation').getByRole('link', { name: /^Proposals 1 waiting/ });
  await expect(waiting).toBeVisible({ timeout: 2_000 });
  // Nothing takes the place of the text before the user asks for it.
  await expect(change(page)).toHaveCount(0);
});

test('D0.3.9 after a lost connection the browser shows the current state', async ({
  page,
  service,
}) => {
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 2, 'Shorter, please.');
  await page.route('**/api/events', (route) => route.abort());
  await service.restart();
  await agent.propose(id, 2, 'The first paragraph.', { comment_id });
  const text = TEXT.replace('The end.', 'The end, changed on another device.');
  const { draft_revision } = await read(page, id);
  await ask(page, 'PUT', `/api/documents/${id}/draft`, { text, draft_revision });
  await page.waitForTimeout(1_500);
  await expect(card(page, 2)).not.toContainText('Proposal ready');

  await page.unroute('**/api/events');
  await expect(card(page, 2)).toContainText('Proposal ready');
  await expect(editor(page)).toContainText('The end, changed on another device.');
});

test('UC-5 the changes of a proposal are shown, and accepting it makes a version', async ({
  page,
}) => {
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 2, 'Shorter, please.');
  await agent.propose(id, 2, 'The first paragraph has words.', { comment_id, note: 'Done.' });
  await review(page, 'Claude Code');
  await expect(change(page)).toHaveText('The first paragraph has some words in it.');
  await expect(change(page).locator('del')).toHaveText(['some ', ' in it']);
  await page.getByRole('button', { name: 'in Markdown' }).click();
  await expect(change(page).locator('ins')).toHaveText('The first paragraph has words.\n');
  await page.getByRole('button', { name: 'in text' }).click();
  // Looking at a proposal changes nothing.
  await page.waitForTimeout(1_500);
  expect((await read(page, id)).draft_revision).toBe(1);

  await page.getByRole('button', { name: 'Accept' }).click();
  if (isPhone(page)) {
    await expect(page.getByText('Accepted.')).toBeVisible();
    await page.getByRole('link', { name: 'Open the whole document' }).click();
  } else {
    await expect(card(page, 2)).toContainText('Closed: accepted');
  }
  await expect(editor(page).locator('p').first()).toHaveText('The first paragraph has words.');
  await expect(status(page)).toHaveText('Saved');
  expect((await read(page, id)).text).toBe(TEXT.replace('some words in it', 'words'));

  await page.getByRole('link', { name: 'History' }).click();
  const last = page.locator('.versions button').first();
  await expect(last).toContainText('Claude Code');
  await expect(last).toContainText('Edit for a comment');
  if (isPhone(page)) await last.click();
  await expect(page.locator('.version dl')).toContainText('Shorter, please.');
  await page.getByRole('link', { name: 'Open the proposal' }).click();
  await expect(page.getByText('Accepted.')).toBeVisible();
});

test('UC-5 a double click on “Review” does not accept the proposal', async ({ page }) => {
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 2, 'Shorter, please.');
  await agent.propose(id, 2, 'The first paragraph.', { comment_id });
  const button = page.getByRole('button', { name: 'Review: the proposal of Claude Code' });
  await button.click({ trial: true }); // it is there and does not move any more
  const box = await button.boundingBox();
  if (!box) throw new Error('not visible');
  const accept = page.getByRole('button', { name: 'Accept' });
  const twice = async (x: number, y: number) => {
    await page.mouse.click(x, y);
    await expect(accept).toBeVisible();
    await page.mouse.click(x, y);
  };
  await twice(box.x + box.width / 2, box.y + box.height / 2);
  await expect(accept).toBeEnabled();

  if (!isPhone(page)) {
    // The Enter key that is held down on “Review” does not go on to the next button.
    await page.getByRole('button', { name: 'Hide the changes' }).click();
    await button.focus();
    await page.keyboard.down('Enter');
    await expect(accept).toBeEnabled();
    for (let i = 0; i < 5; i++) await page.keyboard.down('Enter');
    await page.keyboard.up('Enter');
  } else {
    // The bar with the decision appears under the finger that has opened the page.
    const place = await accept.boundingBox();
    if (!place) throw new Error('not visible');
    await page.getByRole('link', { name: 'All proposals' }).click();
    await page
      .getByRole('main')
      .getByRole('link', { name: /Review/ })
      .click();
    await expect(accept).toBeVisible();
    await page.mouse.click(place.x + place.width / 2, place.y + place.height / 2);
  }
  await page.waitForTimeout(300);
  expect(await reasons(page, id)).toEqual(['imported']);
  await accept.click();
  await expect.poll(() => reasons(page, id)).toEqual(['imported', 'accepted']);
});

test('UC-5 the text can be edited beside the shown changes and after the acceptance', async ({
  page,
}) => {
  test.skip(isPhone(page), 'on a phone a proposal has a page of its own');
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 4, 'Another item.');
  await agent.propose(id, 4, '- one\n- two\n- more\n- three', { comment_id });
  await review(page, 'Claude Code');
  await expect(change(page).locator('ins')).toHaveText('more');

  await type(page, 'The end.', ' Mine');
  await page.getByRole('button', { name: 'Accept' }).click();
  await expect(card(page, 4)).toContainText('Closed: accepted');
  // The cursor is still where the user typed. The text cannot be edited until the page has it.
  await expect(editor(page)).toHaveAttribute('contenteditable', 'true');
  await editor(page).focus();
  await page.keyboard.type(' too');
  await expect(status(page)).toHaveText('Saved');
  const text = TEXT.replace('- three', '- more\n- three').replace('The end.', 'The end. Mine too');
  expect((await read(page, id)).text).toBe(text);

  await card(page, 4).getByRole('button', { name: 'Reopen' }).click();
  await expect(card(page, 4)).toContainText('Open');
});

test('UC-6 a rejected proposal changes nothing, and the thread goes on', async ({ page }) => {
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 2, 'nothing: shorter, please.');
  await expect(card(page, 2)).toContainText('Tiro could not answer');
  await agent.propose(id, 2, 'Too short.', { comment_id });
  await review(page, 'Claude Code');
  await page.getByRole('button', { name: 'Reject' }).click();
  if (isPhone(page)) {
    await expect(page.getByText('Rejected by you.')).toBeVisible();
    await page.getByRole('link', { name: 'Open the whole document' }).click();
  }
  await expect(card(page, 2)).toContainText('Proposal rejected');
  expect((await read(page, id)).text).toBe(TEXT);

  await card(page, 2).getByRole('textbox', { name: 'Reply' }).fill('nothing: keep “first”.');
  await card(page, 2).getByRole('button', { name: 'Reply' }).click();
  await expect(card(page, 2)).toContainText('You: nothing: keep “first”.');
  await expect(card(page, 2).getByRole('textbox', { name: 'Reply' })).toHaveValue('');
  await expect(card(page, 2)).toContainText('Tiro could not answer');
  await agent.call('reply_to_comment', { comment_id, text: 'Only this word?' });
  await expect(card(page, 2)).toContainText('Claude Code replied');
  await agent.propose(id, 2, 'The first.', { comment_id });
  await expect(card(page, 2)).toContainText('Proposal ready');

  await card(page, 2).getByRole('button', { name: 'Close the comment' }).click();
  await expect(card(page, 2)).toContainText('Closed: by you');
  await page.reload();
  await expect(editor(page)).toBeVisible();
  await expect(card(page, 2)).toHaveCount(0);
  await page.locator('.document .menu summary').click();
  await page.getByRole('button', { name: 'Show closed comments' }).click();
  await expect(card(page, 2)).toContainText('Closed: by you');
});

test('D0.3.3 an out-of-date proposal shows where the texts disagree and cannot be accepted', async ({
  page,
}) => {
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 2, 'nothing: shorter, please.');
  await expect(card(page, 2)).toContainText('Tiro could not answer');
  await agent.propose(id, 2, 'The first paragraph.', { comment_id });
  await expect(card(page, 2)).toContainText('Proposal ready');
  await type(page, 'The first paragraph has some words in it.', ' Mine');
  await expect(card(page, 2)).toContainText('Proposal out of date');
  await review(page, 'Claude Code');
  await expect(page.getByRole('button', { name: 'Accept' })).toBeDisabled();
  await expect(change(page)).toContainText('The text and the proposal disagree here');
  await expect(change(page).locator('del').first()).toContainText('has some words in it. Mine');
  await page.getByRole('button', { name: 'Reject' }).click();
  if (isPhone(page)) await expect(page.getByText('Rejected by you.')).toBeVisible();
  else await expect(card(page, 2)).toContainText('Proposal rejected');
});

test('D0.3.5 a text that has changed since is not accepted before the user sees it', async ({
  page,
}) => {
  await page.route('**/api/events', (route) => route.abort());
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 2, 'Shorter, please.');
  await agent.propose(id, 2, 'The first paragraph.', { comment_id });
  await page.goto(`/proposals/1`);
  await expect(change(page)).toBeVisible();

  const text = TEXT.replace('The end.', 'The end, changed on another device.');
  const { draft_revision } = await read(page, id);
  await ask(page, 'PUT', `/api/documents/${id}/draft`, { text, draft_revision });
  await page.getByRole('button', { name: 'Accept' }).click();
  await expect(
    page.getByText('Not accepted: the text was changed.', { exact: false }),
  ).toBeVisible();
  expect((await read(page, id)).text).toBe(text);

  await page.getByRole('button', { name: 'Accept' }).click();
  await expect(page.getByText(/^(Accepted\.|Closed: accepted)$/).first()).toBeVisible();
  const accepted = text.replace(
    'The first paragraph has some words in it.',
    'The first paragraph.',
  );
  expect((await read(page, id)).text).toBe(accepted);
});

test('D0.3.5 a proposal can only be accepted while its changes are on the screen', async ({
  page,
}) => {
  test.skip(isPhone(page), 'on a phone a proposal has a page of its own');
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 3, 'Shorter, please.');
  await agent.propose(id, 3, 'The second one is short.', { comment_id });
  await review(page, 'Claude Code');
  const accept = page.getByRole('button', { name: 'Accept' });
  await expect(accept).toBeEnabled();

  // Another device changes the block above, where the shown changes are attached.
  let isSeen = false;
  await page.route('**/api/proposals/*', async (route) => {
    await expect(accept).toBeDisabled();
    isSeen = true;
    await route.continue();
  });
  const { draft_revision } = await read(page, id);
  const other = TEXT.replace('has some words', 'has other words');
  await ask(page, 'PUT', `/api/documents/${id}/draft`, { text: other, draft_revision });
  await expect(editor(page)).toContainText('has other words');
  await expect(accept).toBeEnabled();
  await expect(change(page).locator('ins')).not.toHaveCount(0);
  expect(isSeen).toBe(true);
});

test('D0.3.5 after a choice between two texts the user has to look at the proposal again', async ({
  page,
}) => {
  test.skip(isPhone(page), 'on a phone a proposal has a page of its own');
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 3, 'Shorter, please.');
  await agent.propose(id, 3, 'The second one is short.', { comment_id });
  const button = page.getByRole('button', { name: 'Review: the proposal of Claude Code' });
  await expect(button).toBeVisible();
  // This page hears nothing about the text of the other device.
  await page.route('**/api/events', (route) => route.abort());
  await page.evaluate(() => window.dispatchEvent(new Event('online')));
  const { draft_revision } = await read(page, id);
  const other = TEXT.replace('The end.', 'The end there.');
  await ask(page, 'PUT', `/api/documents/${id}/draft`, { text: other, draft_revision });
  await type(page, 'The first paragraph has some words in it.', ' Mine');
  await button.click();
  await page.getByRole('button', { name: 'Keep my text' }).click();
  await expect(editor(page)).toContainText('in it. Mine');
  await expect(button).toBeVisible();
  await expect(page.getByRole('button', { name: 'Accept' })).toHaveCount(0);
  await button.click();
  await expect(change(page).locator('ins')).not.toHaveCount(0);
  await page.getByRole('button', { name: 'Accept' }).click();
  await expect(card(page, 3)).toContainText('Closed: accepted');
});

test('UC-5 the user chooses between the proposals of two agents', async ({ page }) => {
  test.skip(isPhone(page), 'the list of proposals leads to each of them');
  const id = await open(page, TEXT);
  const [first, second] = [await Agent.connect(page, 'One'), await Agent.connect(page, 'Two')];
  const comment_id = await comment(page, 2, 'Shorter, please.');
  await first.propose(id, 2, 'The first paragraph.', { comment_id });
  await second.propose(id, 2, 'A paragraph.', { comment_id });
  await review(page, 'One');
  await expect(change(page).locator('ins')).toHaveCount(0);
  await page.getByRole('button', { name: 'Review: the proposal of Two' }).click();
  await expect(change(page).locator('ins')).toContainText('A paragraph.');
  await expect(change(page)).toHaveCount(1);
  await page.getByRole('button', { name: 'Accept' }).click();
  await expect(card(page, 2)).toContainText('Closed: accepted');
  await expect(editor(page).locator('p').first()).toHaveText('A paragraph.');
  expect(await ask(page, 'GET', '/api/proposals')).toEqual([]);
});

test('UC-5 a proposal without a comment has a card beside the changed block', async ({ page }) => {
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  await agent.propose(id, 5, '| Room | Seats |\n| ---- | ----: |\n| Red  |    20 |', {
    note: 'The blue room is gone.',
  });
  const proposal = page.getByRole('region', { name: 'Proposal for block 5' });
  await expect(proposal).toContainText('Claude Code: The blue room is gone.');
  await review(page, 'Claude Code');
  await expect(change(page).locator('del')).toHaveText(['Blue', '10']);
  await page.getByRole('button', { name: 'Accept' }).click();
  await expect.poll(async () => (await read(page, id)).text).not.toContain('Blue');
  await expect(proposal).toHaveCount(0);
});

test('UC-6 a closed comment whose block was deleted is reopened on another one', async ({
  page,
}) => {
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  const comment_id = await comment(page, 3, 'Shorter, please.');
  await agent.call('reply_to_comment', { comment_id, text: 'Which word can go?' });
  await expect(card(page, 3)).toContainText('Which word can go?');
  const text = TEXT.replace('The second one is about something else.\n\n', '');
  const { draft_revision } = await read(page, id);
  const draft = { text, draft_revision };
  await ask(page, 'POST', `/api/documents/${id}/versions`, { reason: 'saved', draft });
  await expect(editor(page)).not.toContainText('The second one');

  // The user sees at once what became of the comment, at the place where it was.
  const closed = page.getByRole('region', { name: 'Comment on deleted block' });
  await expect(closed).toContainText('Closed: its block was deleted');
  const [place, list] = [
    await closed.boundingBox(),
    await editor(page).locator('ul').boundingBox(),
  ];
  if (!isPhone(page)) expect(Math.abs((place?.y ?? 0) - (list?.y ?? 0))).toBeLessThan(2);
  await page.reload();
  await expect(editor(page)).toBeVisible();
  await expect(closed).toHaveCount(0);

  await page.locator('.document .menu summary').click();
  await page.getByRole('button', { name: 'Show closed comments' }).click();
  await expect(closed).toContainText('Closed: its block was deleted');
  await expect(closed).toContainText('The second one is about something else.');
  await expect(closed).toContainText('Claude Code: Which word can go?');
  await closed.getByRole('button', { name: 'Reopen' }).click();
  await expect(page.getByText('Press the number of the block for this comment')).toBeVisible();
  await number(page, 2).click();
  await expect(card(page, 2)).toContainText('Claude Code replied');
  await expect(card(page, 2)).toContainText('Shorter, please.');
});

test('UC-4 a comment that could not be sent is not lost', async ({ page }) => {
  await open(page, TEXT);
  await number(page, 2).click();
  const field = page.getByPlaceholder('Write what to change');
  await field.fill('A long thought.');
  await page.route('**/comments', (route) => route.abort());
  await page.getByRole('button', { name: 'Send to Tiro' }).click();
  await expect(page.getByText(/^Not sent\./)).toBeVisible();
  await expect(field).toHaveValue('A long thought.');
  await page.unroute('**/comments');

  // The session ends, and the user signs in again.
  await ask(page, 'POST', '/api/logout-all');
  await page.getByRole('button', { name: 'Send to Tiro' }).click();
  await signIn(page);
  await number(page, 2).click();
  await expect(field).toHaveValue('A long thought.');
  await page.getByRole('button', { name: 'Send to Tiro' }).click();
  await expect(card(page, 2)).toContainText('A long thought.');
  await number(page, 3).click();
  await expect(field).toHaveValue('');
});

/** Requests to this address are answered only after the returned function was called. */
async function hold(page: Page, address: string, method: string): Promise<() => void> {
  let answer = () => {};
  const held = new Promise<void>((resolve) => (answer = resolve));
  await page.route(address, async (route) => {
    if (route.request().method() === method) await held;
    await route.continue();
  });
  return answer;
}

test('UC-4 what is typed while a comment is being sent is not lost', async ({ page }) => {
  await open(page, TEXT);
  await number(page, 2).click();
  const field = page.getByPlaceholder('Write what to change');
  await field.fill('Shorter, please.');
  const answer = await hold(page, '**/comments', 'POST');
  await page.getByRole('button', { name: 'Send to Tiro' }).click();
  await field.press('End');
  await field.pressSequentially(' And one more thought.');
  answer();
  await expect(card(page, 2)).toContainText('Shorter, please.');
  await expect(field).toHaveValue('And one more thought.');
  await page.getByRole('button', { name: 'Send to Tiro' }).click();
  await expect(card(page, 2)).toHaveCount(2);
  await expect(page.getByRole('button', { name: 'Send to Tiro' })).toBeHidden();
});

test('UC-3 a change from another device appears without moving the cursor', async ({ page }) => {
  const id = await open(page, TEXT);
  await type(page, 'The end.', ' Mine');
  await expect(status(page)).toHaveText('Saved');
  const { text, draft_revision } = await read(page, id);
  const other = text.replace('The first paragraph', 'The 1st paragraph');
  await ask(page, 'PUT', `/api/documents/${id}/draft`, { text: other, draft_revision });
  await expect(editor(page)).toContainText('The 1st paragraph');
  await page.keyboard.type(' too');
  await expect(status(page)).toHaveText('Saved');
  expect((await read(page, id)).text).toBe(other.replace('The end. Mine', 'The end. Mine too'));
});

test('UC-3 the user goes on typing while several blocks change on another device', async ({
  page,
}) => {
  const text = `${TEXT}\n- last\n`; // the editor adds an empty paragraph after a list
  const id = await open(page, text);
  await type(page, 'The second one is about something else.', ' Mine');
  await expect(status(page)).toHaveText('Saved');
  const { draft_revision } = await read(page, id);
  const other = text
    .replace('something else.', 'something else. Mine')
    .replace('The first paragraph', 'The 1st paragraph')
    .replace('The end.', 'The very end.');
  await ask(page, 'PUT', `/api/documents/${id}/draft`, { text: other, draft_revision });
  await expect(editor(page)).toContainText('The very end.');
  await page.keyboard.type(' too');
  await expect(status(page)).toHaveText('Saved');
  expect((await read(page, id)).text).toBe(other.replace('else. Mine', 'else. Mine too'));
});

test('UC-4 the user goes on typing in the text while a comment is being sent', async ({ page }) => {
  const id = await open(page, TEXT);
  const answer = await hold(page, '**/comments', 'POST');
  await number(page, 2).click();
  await page.locator('#new-comment').fill('Shorter, please.');
  await page.getByRole('button', { name: 'Send to Tiro' }).click();
  await type(page, 'The end.', ' Typed');
  answer();
  await expect(card(page, 2)).toContainText('Shorter, please.');
  await expect(page.locator('#new-comment')).toBeHidden();
  await page.keyboard.type(' meanwhile.');
  await expect
    .poll(async () => (await read(page, id)).text)
    .toBe(TEXT.replace('The end.', 'The end. Typed meanwhile.'));
});

test('UC-4 another block is chosen while a comment is being sent', async ({ page }) => {
  const id = await open(page, TEXT);
  const answer = await hold(page, '**/draft', 'PUT');
  await type(page, 'The end.', ' Mine');
  await number(page, 2).click();
  const field = page.locator('#new-comment');
  await field.fill('For block 2.');
  await page.getByRole('button', { name: 'Send to Tiro' }).click();
  await number(page, 4).click();
  answer();
  await expect(page.getByText('Comment on block 4', { exact: true })).toBeVisible();
  await expect(field).toBeFocused();
  await expect(field).toHaveValue('');
  const { comments } = await ask<CommentList>(page, 'GET', `/api/documents/${id}/comments`);
  expect(comments.map(({ text, block_index }) => [text, block_index])).toEqual([
    ['For block 2.', 2],
  ]);
});

test('UC-4 a comment goes to the block that was chosen, whatever changes meanwhile', async ({
  page,
}) => {
  const text = `${TEXT}\n- last\n`;
  const id = await open(page, text);
  const second = 'The second one is about something else.';
  await number(page, 3).click();
  const field = page.locator('#new-comment');
  await field.fill('Shorter, please.');

  // The user types a paragraph above it.
  const start = { x: 1, y: 5 }; // in front of the first letter
  await editor(page).getByText(second, { exact: true }).click({ position: start });
  await page.keyboard.press('Enter');
  await page.keyboard.press('ArrowUp');
  await page.keyboard.type('A new one.');
  await expect(status(page)).toHaveText('Saved');
  await expect(page.getByText('Comment on block 4', { exact: true })).toBeVisible();

  // Another device changes a block above and one below, and removes the first one.
  const now = await read(page, id);
  const other = now.text
    .replace('The first paragraph', 'The 1st paragraph')
    .replace('The end.', 'The very end.')
    .replace('# Plan\n\n', '');
  const { draft_revision } = now;
  await ask(page, 'PUT', `/api/documents/${id}/draft`, { text: other, draft_revision });
  await expect(editor(page)).toContainText('The very end.');
  await expect(page.getByText('Comment on block 3', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Send to Tiro' }).click();
  await expect(card(page, 3)).toContainText('Shorter, please.');
  const { comments } = await ask<CommentList>(page, 'GET', `/api/documents/${id}/comments`);
  expect(comments[0]).toMatchObject({ block_index: 3, block_text: second });

  // The chosen block itself is removed.
  await number(page, 6).click();
  await field.fill('And this?');
  const last = await read(page, id);
  await ask(page, 'PUT', `/api/documents/${id}/draft`, {
    text: other.replace('The very end.\n\n', ''),
    draft_revision: last.draft_revision,
  });
  await expect(
    page.getByText('The block was deleted. Press the number of another one.'),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Send to Tiro' }).click();
  await number(page, 1).click();
  await expect(field).toHaveValue('And this?');
  await page.getByRole('button', { name: 'Send to Tiro' }).click();
  await expect(card(page, 1)).toContainText('And this?');
});

test('UC-10 the list of proposals leads to each of them and follows the changes', async ({
  page,
}) => {
  const id = await open(page, TEXT);
  const agent = await Agent.connect(page, 'Claude Code');
  await agent.propose(id, 2, 'The first paragraph.', { note: 'Shorter.' });
  await leave(page);
  await page
    .getByRole('navigation')
    .getByRole('link', { name: /^Proposals/ })
    .click();
  await expect(page.getByRole('heading', { name: 'Proposals' })).toBeVisible();
  await expect(
    page.getByText('1 waiting. Documents do not change', { exact: false }),
  ).toBeVisible();
  const second = await agent.propose(id, 6, 'The very end.', { note: 'Clearer.' });
  await expect(page.getByRole('row', { name: /Clearer\./ })).toBeVisible();
  if (!isPhone(page)) {
    await expect(page.getByRole('row', { name: /Clearer\./ }).locator('ins')).toHaveText('very ');
  }

  await page
    .getByRole('row', { name: /Clearer\./ })
    .getByRole('link', { name: /^Review/ })
    .click();
  await expect(page.getByRole('button', { name: 'Accept' })).toBeVisible();
  await expect(change(page).locator('ins')).toHaveText('very ');
  await ask(page, 'POST', `/api/proposals/${second}/reject`);
  await expect(page.getByText('Rejected by you.', { exact: false })).toBeVisible();
  const review = await ask<Review>(page, 'GET', `/api/proposals/${second}`);
  expect(review.state).toBe('rejected');
});

test('UC-2 a change from elsewhere does not disturb the user in the library', async ({ page }) => {
  await open(page, TEXT);
  await leave(page);
  const rows = page.getByRole('main').getByRole('row');
  await rows.filter({ hasText: 'Concept' }).locator('summary').click();
  await page.getByRole('button', { name: 'Rename' }).click();
  await page.keyboard.type('New na');
  for (const name of ['Another', 'A third', 'A fourth', 'A fifth', 'A sixth']) {
    await ask<DocumentText>(page, 'POST', '/api/documents', { name, folder_id: null });
    await page.waitForTimeout(100);
  }
  // While it waits it asks once a second, however many changes there were.
  let requests = 0;
  page.on('request', (request) => (requests += request.url().endsWith('/api/tree') ? 1 : 0));
  await page.waitForTimeout(2_500);
  expect(requests).toBeLessThanOrEqual(3);
  await page.keyboard.type('me');
  await page.keyboard.press('Enter');
  await expect(rows.filter({ hasText: 'New name' })).toBeVisible();
  await expect(rows.filter({ hasText: 'Another' })).toBeVisible();
});
