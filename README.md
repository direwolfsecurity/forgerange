# ForgeRange

A cyber-range management and analytics platform. It authors "experiences"
(training scenarios), provisions them onto Proxmox VMs, captures learner
behavior as xAPI telemetry, and scores it against pedagogical frameworks
(MITRE ATT&CK, Dreyfus, Bloom).

> This file is intentionally short. The authoritative guide for working in this
> repo is [`CLAUDE.md`](./CLAUDE.md); the design specs live in [`docs/`](./docs).
> (An older Phase-1 scaffold README used to live here with out-of-date dirs and
> ports — it has been replaced by this pointer.)

## Deployed nodes

| Node          | IP                | Components                           |
| ------------- | ----------------- | ------------------------------------ |
| DB            | `192.168.100.200` | PostgreSQL 16 (authoritative schema) |
| Analytics     | `192.168.100.201` | Yet Analytics SQL LRS + Grafana      |
| Range Manager | `192.168.100.202` | FastAPI backend + Next.js frontend   |

## Layout

- `app/` — FastAPI backend (flat package; the repo root is the import root).
- `runtime/` — provisioning/orchestration stack (Proxmox, Zeek sensors, traffic
  mirroring, session allocation).
- `frontend/` — Next.js 16 app (App Router, React 19, Tailwind v4, shadcn/ui).
- `config/` — JSON descriptors for infra and experiences.
- `db/` — database-first schema management (`db/schema.sql` is the source of
  truth; see `db/readme.md`).
- `docs/` — authoritative design specs.
- `scripts/` — the governance assertion harness (`scripts/check_all.sh`).

## Running

```bash
./run.sh                     # backend: uvicorn app.main:app on 127.0.0.1:8000
cd frontend && npm run dev   # frontend: :3000
bash scripts/check_all.sh    # governance gate (run before considering work done)
```

See [`CLAUDE.md`](./CLAUDE.md) for architecture, conventions, and the
database-first schema workflow.

---

Maintained by Tim Rosenberg — Dire Wolf Security / ForgeRange Project.

## License

- **Code:** [AGPL-3.0](LICENSE-CODE). If you run a changed ForgeRange as a service for other people, you must offer them your changed source too.
- **Docs and design specs:** [CC BY-SA 4.0](LICENSE).

Use it, change it, even in something you sell. Two conditions: credit "Dire Wolf Security / Tim Rosenberg",
and release your changed version under the same license so it stays free for the next person.

## About Dire Wolf Security

Dire Wolf Security is a **fictional company**, made up for teaching. It is not a registered business.
It sells nothing, offers no services and is not tied to any school, employer or real company.
Any resemblance to a real organization is a coincidence.

The content is real, though: written by Tim Rosenberg, free to use, copy and change.

Views are my own (Tim Rosenberg), not those of any school, employer or other organization.
