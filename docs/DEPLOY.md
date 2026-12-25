# Deployment

Clio Docs runs as one Docker container on a Linux server. Tailscale Serve on the same server accepts HTTPS and passes the requests to the container, so devices in your Tailscale network can open the service from anywhere. If you want, devices in your home network can also open it by the server's IP address, without Tailscale. The design is described in [ARCHITECTURE.md](../specification/ARCHITECTURE.md#deployment).

In the examples, replace `server.example.ts.net` with the server's name in Tailscale, and `192.168.1.10` with its IP address in the home network.

## What is where

| Place | What it holds |
| --- | --- |
| GitHub container registry, `ghcr.io/ichmaster/clio-docs` | The images: `sha-<commit>` for the last commit of every push to `main`, `vA.B.C` for every release |
| Your computer, this repository | `deploy/deploy.sh`, and `deploy/.server` with the SSH name of the server (git ignores it) |
| Server, `~/clio-docs/clio.env` | The configuration and the secrets. You write it; no script reads or copies it |
| Server, `~/clio-docs/compose.override.yaml` | Optional: the address in the home network. You write it |
| Server, `~/clio-docs/data/` | The library: the SQLite file, `backups/` with its daily copies ([BACKUP.md](BACKUP.md)), and `claude/` with the files of Tiro's program |
| Server, `~/clio-docs/compose.yaml`, `.env` and `working-tags` | Written by the script: the container, the tag of the image that was started, and the last two tags that worked |

## First deployment

You need Docker 28 or newer with the compose plugin and Tailscale on the server, and an SSH key that lets your computer in. The user on the server must have the id 1000 (`id -u`), because the container writes to `data/` with that id. An older Docker lets the home network reach the port that is meant only for Tailscale Serve, so the script refuses it. The image is public, like this repository, so the server needs no sign-in to download it.

1. **Make the password hash.** On the server:

   ```bash
   docker run --rm -it ghcr.io/ichmaster/clio-docs:edge python -m server.hash_password
   ```

   Type the password twice. The command prints one line that starts with `CLIO_PASSWORD_HASH=`.

2. **Write the configuration.** On the server:

   ```bash
   mkdir -p ~/clio-docs/data
   touch ~/clio-docs/clio.env && chmod 600 ~/clio-docs/clio.env
   nano ~/clio-docs/clio.env
   ```

   ```text
   CLIO_PUBLIC_URL=https://server.example.ts.net:8220
   CLIO_PASSWORD_HASH=…the printed value…
   ```

   The address must be exactly the one you will open in the browser, with its port. With another address, signing in is refused.

3. **Connect Tailscale.** On the server, once; the setting survives a reboot:

   ```bash
   sudo tailscale serve --bg --https=8220 http://127.0.0.1:8220
   tailscale serve status
   ```

   Other services on other ports of the same name are not affected. Do not use `tailscale funnel`: it would open the service to the internet.

4. **Deploy.** On your computer, in this repository:

   ```bash
   echo "the SSH name of the server" > deploy/.server
   deploy/deploy.sh --dry-run
   deploy/deploy.sh
   ```

   The last line must be `deploy: OK: … runs and /health answers`.

5. **Check.** Connect the phone to Tailscale, open `https://server.example.ts.net:8220` and sign in. Do the same on the computer, or open its address in the home network.

## Connect Tiro to Claude

Tiro, the built-in agent, answers comments with your own Claude subscription (Pro, Max, Ultra, Team or Enterprise). Without it everything else works, and new comments say "Tiro is not connected to Claude".

1. On a computer with Claude Code and a browser, run `claude setup-token` and approve the request. It prints a token that is valid for one year.

2. On the server, add the token to `clio.env`:

   ```bash
   nano ~/clio-docs/clio.env
   ```

   ```text
   CLAUDE_CODE_OAUTH_TOKEN=…the printed token…
   ```

   Do not set `ANTHROPIC_API_KEY`: every answer would then be charged to that key.

3. Restart the service:

   ```bash
   cd ~/clio-docs && docker compose up --detach
   ```

4. Open Settings. After the first answer it says "Connected to your Claude subscription". On the comments that Tiro could not answer before, press "Try again".

Repeat these steps when the token has ended or you have revoked it. Tiro needs about 1 GB of free memory while it works. To use a faster model, add `CLIO_TIRO_MODEL=claude-sonnet-5-6` to `clio.env`.

## The address in the home network

With this address, a computer at home opens Clio Docs without Tailscale. The connection is not encrypted, so another device in the home network could read the password and the documents on their way. Do not use it in a network that you share with people you do not trust, and do not forward the port on the router.

1. The server needs a fixed IP address in the home network, usually a DHCP reservation on the router. If the address changes, the container cannot start until you correct the file from step 2.

2. On the server, write `~/clio-docs/compose.override.yaml` with that address in both lines:

   ```yaml
   services:
     clio:
       environment:
         CLIO_HOME_URL: http://192.168.1.10:8220
       ports:
         - "192.168.1.10:8220:8221"
   ```

   The container has a port of its own for this address, 8221. Do not publish its port 8220 there: that one trusts what the reverse proxy says about the device.

3. Run `deploy/deploy.sh` again, or `cd ~/clio-docs && docker compose up --detach` on the server.

Each address has its own sign-in, and both show the same library. To close the address, delete the file and repeat the last step.

## Update

```bash
git pull
deploy/deploy.sh            # the current commit; wait until its CI run has passed
deploy/deploy.sh v0.1.0     # or a release
```

The script downloads the image before it touches the running service, so a missing image changes nothing. The restart takes a few seconds, and everyone stays signed in. The script keeps the new image and the previous one that worked, and removes the other images of Clio Docs.

To go back, run the script with the earlier tag; it prints that tag when an update fails. An older image cannot always read a database that a newer one has changed. The release notes say when that is the case.

## Change the password

Repeat step 1, replace the line in `clio.env`, and on the server run:

```bash
cd ~/clio-docs && docker compose up --detach
```

Devices that are signed in stay signed in. To sign them out, use "Sign out on all devices" in Settings.

## When something does not work

| What you see | What to do |
| --- | --- |
| The browser does not find the address | Check that Tailscale is connected on this device, and that `tailscale serve status` on the server lists port 8220 |
| `502` from the address in Tailscale | The container does not run. On the server, `cd ~/clio-docs && docker compose up --detach` starts it or says why it cannot; `docker compose logs --tail 50` says why it stopped |
| `cannot assign requested address` when the container starts | The server does not have the IP address written in `compose.override.yaml`: it is mistyped, or the router gave the server another one (`hostname -I`). Docker then does not start the container at all, so the address in Tailscale is closed too. Correct the file or delete it, and run `docker compose up --detach` |
| Only the address in the home network does not answer | Compare it with the server's current one (`hostname -I`), and check that `compose.override.yaml` names port 8221 as above |
| "The request was refused. Open Clio Docs at its usual address and try again." | `CLIO_PUBLIC_URL` in `clio.env`, or `CLIO_HOME_URL` in `compose.override.yaml`, differs from the address in the browser. Correct it and run `docker compose up --detach` |
| Comments say "Tiro is not connected to Claude" | The token is missing, mistyped or has ended: see [Connect Tiro to Claude](#connect-tiro-to-claude) |
| Comments say "Tiro could not answer" | The comment names the reason. `docker compose logs --tail 50` has a line for every failed run |
| The log says `Configuration: …` | The named variable in `clio.env` or `compose.override.yaml` is missing or wrong |
| The log says `unable to open database file` | `~/clio-docs/data` does not belong to the user with the id 1000 |
| "Too many wrong passwords" and you cannot wait | `docker compose restart` on the server resets the delay |
