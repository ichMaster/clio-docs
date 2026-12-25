# Sample documents

Markdown documents for the server tests, the interface tests and trying the application by hand. The editor and the server must find the same blocks in every one of them, and a block that was not edited must stay byte for byte the same. `blocks.json` has the blocks of every file as `[kind, first line, last line]`, counted from 1; both sides are compared with it.

`tests/contract/test_samples.py` and `web/tests/samples.test.ts` read every `.md` file here, this one included. After adding a file, run `uv run python -m tests.contract.test_samples` to write `blocks.json`, and look at the result.

This repository is public. Put only invented texts here, never a personal document.
