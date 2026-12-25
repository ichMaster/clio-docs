# Deployment

Clio Docs runs as one Docker container on a Linux server. Tailscale Serve on the same server accepts HTTPS and passes the requests to the container, so only devices in your Tailscale network can open the service. The design is described in [ARCHITECTURE.md](../specification/ARCHITECTURE.md#deployment).

In the examples, replace `server.example.ts.net` with the server's name in Tailscale.

## What is where

| Place | What it holds |
| --- | --- |
| GitHub container registry, `ghcr.io/ichmaster/clio-docs` | The images: `sha-<commit>` for the last commit of every push to `main`, `vA.B.C` for every release |
| Your computer, this repository | `deploy/deploy.sh`, and `deploy/.server` with the SSH name of the server (git ignores it) |
| Server, `~/clio-docs/clio.env` | The configuration and the secrets. You write it; no script reads or copies it |
| Server, `~/clio-docs/data/` | The library: the SQLite file |
| Server, `~/clio-docs/compose.yaml`, `.env` and `working-tags` | Written by the script: the container, the tag of the image that was started, and the last two tags that worked |

## First deployment

You need Docker with the compose plugin and Tailscale on the server, and an SSH key that lets your computer in. The user on the server must have the id 1000 (`id -u`), because the container writes to `data/` with that id.

1. **Make the image public.** GitHub makes a new package private. Open GitHub → your profile → Packages → `clio-docs` → Package settings → Change visibility → Public. The image contains only what is in this public repository.

2. **Make the password hash.** On the server:

   ```bash
   docker run --rm -it ghcr.io/ichmaster/clio-docs:edge python -m server.hash_password
   ```

   Type the password twice. The command prints one line that starts with `CLIO_PASSWORD_HASH=`.

3. **Write the configuration.** On the server:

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

4. **Connect Tailscale.** On the server, once; the setting survives a reboot:

   ```bash
   sudo tailscale serve --bg --https=8220 http://127.0.0.1:8220
   tailscale serve status
   ```

   Other services on other ports of the same name are not affected. Do not use `tailscale funnel`: it would open the service to the internet.

5. **Deploy.** On your computer, in this repository:

   ```bash
   echo "the SSH name of the server" > deploy/.server
   deploy/deploy.sh --dry-run
   deploy/deploy.sh
   ```

   The last line must be `deploy: OK: … runs and /health answers`.

6. **Check.** Connect the computer and the phone to Tailscale, open `https://server.example.ts.net:8220` on both and sign in.

## Update

```bash
git pull
deploy/deploy.sh            # the current commit; wait until its CI run has passed
deploy/deploy.sh v0.1.0     # or a release
```

The script downloads the image before it touches the running service, so a missing image changes nothing. The restart takes a few seconds, and everyone stays signed in. The script keeps the new image and the previous one that worked, and removes the other images of Clio Docs.

To go back, run the script with the earlier tag; it prints that tag when an update fails. An older image cannot always read a database that a newer one has changed. The release notes say when that is the case.

## Change the password

Repeat step 2, replace the line in `clio.env`, and on the server run:

```bash
cd ~/clio-docs && docker compose up --detach
```

Devices that are signed in stay signed in. To sign them out, use "Sign out on all devices" in Settings.

## When something does not work

| What you see | What to do |
| --- | --- |
| The browser does not find the address | Check that Tailscale is connected on this device, and that `tailscale serve status` on the server lists port 8220 |
| `502` from the address | The container does not run. On the server: `cd ~/clio-docs && docker compose ps && docker compose logs --tail 50` |
| "The request was refused. Open Clio Docs at its usual address and try again." | `CLIO_PUBLIC_URL` in `clio.env` differs from the address in the browser. Correct it and run `docker compose up --detach` |
| The log says `Configuration: …` | The named variable in `clio.env` is missing or wrong |
| The log says `unable to open database file` | `~/clio-docs/data` does not belong to the user with the id 1000 |
| "Too many wrong passwords" and you cannot wait | `docker compose restart` on the server resets the delay |
