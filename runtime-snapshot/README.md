# Runtime snapshot

`checkpoint.pkl` is the last durable saved V6 world state exported alongside
the checked-in database snapshot on 10 November 2026. It contains the
simulation clock, scheduled flights, current V5 realtime states and applied
control state. It does not contain any API token.

For a fresh clone, restore this checkpoint together with `database/snapshot.dump`:

```powershell
.\scripts\restore_runtime_snapshot.ps1
docker compose up -d --build
```

The restore script refuses to overwrite an existing database. It is a recovery
tool for a fresh local installation, not a migration tool.
