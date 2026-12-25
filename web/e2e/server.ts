import { type ChildProcess, spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import path from 'node:path';

import { expect, type Page, test as base } from '@playwright/test';

const ROOT = path.resolve(import.meta.dirname, '../..');
const PYTHON = path.join(ROOT, '.venv/bin/python');

export const PASSWORD = 'correct horse battery';
// Made with a low cost: the tests check the rules, not the cost.
const PASSWORD_HASH =
  'scrypt:16:8:3:FJNST2nt6eGaN7lcQYRCMQ==:hoGWFR3wKdhHwaVkcxWPe-EqxNXFxpngGQnj9XuHSuU=';

/**
 * A free port. The tests that run at the same time take theirs from different ranges: the system
 * can give a port to one of them before the service of the other has started to use it.
 */
async function freePort(): Promise<number> {
  const first = 20_000 + 1000 * test.info().parallelIndex;
  for (;;) {
    const port = first + Math.floor(Math.random() * 1000);
    const probe = createServer().listen(port, '127.0.0.1');
    const isFree = await once(probe, 'listening').then(
      () => true,
      () => false, // another program has it
    );
    if (!isFree) continue;
    probe.close();
    await once(probe, 'close');
    return port;
  }
}

/** The real service in its own process, on a free port and with its own data directory. */
export class Service {
  private process: ChildProcess | undefined;
  private output = '';

  private constructor(
    readonly port: number,
    private readonly dataDir: string,
  ) {}

  static async start(): Promise<Service> {
    const service = new Service(await freePort(), await mkdtemp(path.join(tmpdir(), 'clio-e2e-')));
    await service.run();
    return service;
  }

  get url(): string {
    return `http://127.0.0.1:${this.port}`;
  }

  async run(): Promise<void> {
    // As in the container: the client's address comes from X-Forwarded-For.
    // `tests.tiro` is the service with a scripted agent in the place of Claude.
    const options = ['--behind-proxy', '--port', String(this.port)];
    const child = spawn(PYTHON, ['-m', 'tests.tiro', ...options], {
      cwd: ROOT,
      env: {
        PATH: process.env.PATH,
        CLIO_PUBLIC_URL: this.url,
        CLIO_DATA_DIR: this.dataDir,
        CLIO_PASSWORD_HASH: PASSWORD_HASH,
      },
    });
    this.process = child;
    child.stdout.on('data', (data) => (this.output += data));
    child.stderr.on('data', (data) => (this.output += data));
    const deadline = Date.now() + 20_000;
    while (Date.now() < deadline && child.exitCode === null) {
      const answer = await fetch(`${this.url}/health`).catch(() => undefined);
      if (answer?.ok) return;
      await new Promise((resolve) => setTimeout(resolve, 50));
    }
    child.kill('SIGKILL');
    throw new Error(`the service did not start:\n${this.output}`);
  }

  async stop(): Promise<void> {
    const child = this.process;
    if (!child || child.exitCode !== null || child.signalCode !== null) return;
    child.kill('SIGTERM');
    await once(child, 'exit');
  }

  async restart(): Promise<void> {
    await this.stop();
    await this.run();
  }

  async remove(): Promise<void> {
    await this.stop();
    await rm(this.dataDir, { recursive: true, force: true });
  }
}

/** Collect the errors of the page's scripts and everything the Content-Security-Policy blocked. */
export function watch(page: Page): string[] {
  const problems: string[] = [];
  page.on('pageerror', (error) => problems.push(String(error)));
  page.on('console', (message) => {
    if (message.text().includes('Content Security Policy')) problems.push(message.text());
  });
  return problems;
}

export async function signIn(page: Page, password = PASSWORD): Promise<void> {
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
}

export const test = base.extend<{ service: Service }>({
  service: async ({}, use) => {
    const service = await Service.start();
    await use(service);
    await service.remove();
  },
  baseURL: async ({ service }, use) => {
    await use(service.url);
  },
  page: async ({ page }, use) => {
    const problems = watch(page);
    await use(page);
    expect(problems).toEqual([]);
  },
});

export { expect };
