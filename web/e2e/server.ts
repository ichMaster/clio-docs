import { type ChildProcess, spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import path from 'node:path';

import { test as base } from '@playwright/test';

const ROOT = path.resolve(import.meta.dirname, '../..');
const PYTHON = path.join(ROOT, '.venv/bin/python');

export const PASSWORD = 'correct horse battery';
// Made with a low cost: the tests check the rules, not the cost.
const PASSWORD_HASH =
  'scrypt:16:8:3:FJNST2nt6eGaN7lcQYRCMQ==:hoGWFR3wKdhHwaVkcxWPe-EqxNXFxpngGQnj9XuHSuU=';

async function freePort(): Promise<number> {
  const probe = createServer().listen(0, '127.0.0.1');
  await once(probe, 'listening');
  const address = probe.address();
  probe.close();
  await once(probe, 'close');
  if (address === null || typeof address === 'string') throw new Error('no port');
  return address.port;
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
    const child = spawn(PYTHON, ['-m', 'server', '--port', String(this.port)], {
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

export const test = base.extend<{ service: Service }>({
  service: async ({}, use) => {
    const service = await Service.start();
    await use(service);
    await service.remove();
  },
  baseURL: async ({ service }, use) => {
    await use(service.url);
  },
});

export { expect } from '@playwright/test';
