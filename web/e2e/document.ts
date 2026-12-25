import type { Page } from '@playwright/test';

import type { DocumentText, Version } from '../src/api';
import { expect, signIn } from './server';

/** Requests from the page itself, with its session. */
export async function ask<Answer>(page: Page, method: string, address: string, body?: object) {
  return page.evaluate(
    async ([method, address, body]) => {
      const headers = { 'Content-Type': 'application/json' };
      const response = await fetch(address, { method, headers, body });
      return response.status === 204 ? undefined : ((await response.json()) as unknown);
    },
    [method, address, JSON.stringify(body)] as const,
  ) as Promise<Answer>;
}

export const read = (page: Page, id: number) =>
  ask<DocumentText>(page, 'GET', `/api/documents/${id}`);

export async function reasons(page: Page, id: number): Promise<string[]> {
  const versions = await ask<Version[]>(page, 'GET', `/api/documents/${id}/versions`);
  return versions.map(({ reason }) => reason).reverse();
}

export const editor = (page: Page) => page.locator('.ProseMirror');
export const status = (page: Page) => page.locator('.document header').getByRole('status');

export async function open(page: Page, text: string, name = 'Concept'): Promise<number> {
  await page.goto('/');
  await signIn(page);
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
  const body = { name, folder_id: null, text };
  const { id } = await ask<DocumentText>(page, 'POST', '/api/documents', body);
  await page.goto(`/d/${id}`);
  await expect(editor(page)).toBeVisible();
  return id;
}

/** Leave the document without loading the application again. */
export async function leave(page: Page): Promise<void> {
  const navigation = page.getByRole('navigation');
  await navigation.getByRole('link', { name: 'Library', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
}

/** Put the cursor at the end of a block and type. */
export async function type(page: Page, block: string, text: string): Promise<void> {
  const element = editor(page).getByText(block, { exact: true });
  const box = await element.boundingBox();
  // The End key goes to the end of a line, so the click has to be in the last one.
  const last = box ? { position: { x: box.width - 2, y: box.height - 4 } } : {};
  await element.click(last);
  await page.keyboard.press('End');
  await page.keyboard.type(text);
}

/** An agent outside of Clio Docs: it has a token and knows only the MCP address. */
export class Agent {
  private constructor(
    private readonly address: string,
    private readonly token: string,
  ) {}

  static async connect(page: Page, name: string): Promise<Agent> {
    const { token } = await ask<{ token: string }>(page, 'POST', '/api/agent-tokens', { name });
    return new Agent(new URL('/mcp', page.url()).href, token);
  }

  async call<Answer>(tool: string, args: object): Promise<Answer> {
    const response = await fetch(this.address, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${this.token}`,
        'Content-Type': 'application/json',
        Accept: 'application/json, text/event-stream',
      },
      body: JSON.stringify({
        jsonrpc: '2.0',
        id: 1,
        method: 'tools/call',
        params: { name: tool, arguments: args },
      }),
    });
    const { result } = (await response.json()) as {
      result: { isError: boolean; content: { text: string }[]; structuredContent: Answer };
    };
    if (result.isError) throw new Error(result.content[0]?.text);
    return result.structuredContent;
  }

  /** Propose another text for one block of the last version. */
  async propose(
    document: number,
    block: number,
    text: string,
    more: { comment_id?: number; note?: string } = {},
  ): Promise<number> {
    const { version_id } = await this.call<{ version_id: number }>('read_document', {
      document_id: document,
    });
    const { id } = await this.call<{ id: number }>('create_proposal', {
      document_id: document,
      base_version_id: version_id,
      changes: [{ action: 'replace', block, text }],
      ...more,
    });
    return id;
  }
}

export const isPhone = (page: Page) => (page.viewportSize()?.width ?? 0) <= 720;

export const number = (page: Page, block: number) =>
  page.getByRole('button', { name: `Comment on block ${block}`, exact: true });
export const card = (page: Page, block: number) =>
  page.getByRole('region', { name: `Comment on block ${block}`, exact: true });

/** Write a comment as the user does. */
export async function comment(page: Page, block: number, text: string): Promise<number> {
  await number(page, block).click();
  await page.getByLabel(`Comment on block ${block}`, { exact: true }).last().fill(text);
  const [answer] = await Promise.all([
    page.waitForResponse((response) => response.request().method() === 'POST'),
    page.getByRole('button', { name: 'Send to Tiro' }).click(),
  ]);
  await expect(card(page, block)).toContainText(text);
  return ((await answer.json()) as { id: number }).id;
}

/** Open a proposal from its card; on a phone it has a page of its own. */
export async function review(page: Page, agent = ''): Promise<void> {
  await page.getByRole('button', { name: `Review: the proposal of ${agent}` }).click();
  await expect(page.getByRole('button', { name: 'Accept' })).toBeVisible();
}
