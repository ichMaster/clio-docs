# Backups

Once a day the service writes a complete copy of the library: folders, documents, versions, the trash and the signed-in devices. It needs no action. The files are named after the day, for example `clio-2027-01-20.db`, and the last 14 are kept. The day changes at midnight UTC. The first copy is written when the service starts for the first time.

On the server they are in `~/clio-docs/data/backups/`, unless `CLIO_BACKUP_DIR` names another folder. Only the user of the container can read them. They are not encrypted.

When a backup cannot be written, the log says `no backup in CLIO_BACKUP_DIR`, and the service tries again after an hour. To check, look at the newest file:

```bash
ls -l ~/clio-docs/data/backups | tail -1
```

## Keep a copy on another machine

The backups are on the same disk as the library, so they do not help when that disk fails. Copy them to another machine, for example from your computer once a day:

```bash
rsync --archive the-server:clio-docs/data/backups/ ~/Backups/clio-docs/
```

To write them to a second disk of the server, add this to `~/clio-docs/compose.override.yaml` and run `docker compose up --detach`. The folder must exist and belong to the user with the id 1000.

```yaml
services:
  clio:
    environment:
      CLIO_BACKUP_DIR: /backups
    volumes:
      - /mnt/second-disk/clio-docs:/backups
```

## Restore a backup

The whole library returns to the state of that day. To get back one document, look first in its history and in the trash.

1. On the server, stop the service and put the current library aside. The star in `clio.db*` matters: the last changes can be in `clio.db-wal`.

   ```bash
   cd ~/clio-docs
   docker compose stop
   mv data/clio.db* "$(mktemp -d "before-restore-$(date +%F)-XXXX")/"
   ```

   Every restore puts the library into a new folder, so a second attempt with another backup does not replace what the first one put aside.

2. Copy the backup to the place of the library and start the service:

   ```bash
   cp data/backups/clio-2027-01-20.db data/clio.db
   docker compose up --detach
   ```

3. Open Clio Docs and look at the documents. You may have to sign in again. When everything is there, delete the folders `before-restore-…`.

A backup can be opened by the version of Clio Docs that wrote it and by every newer one.
