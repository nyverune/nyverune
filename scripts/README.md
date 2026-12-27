# Dashboard Automation

[`sync_dashboard.py`](sync_dashboard.py) keeps the Nyverune GitHub profile KPIs, pipeline visualization, and README tables synchronized with live GitHub data.

## What It Syncs

1. **GitHub Project #1 (`Nyverune - Projects Pipeline`)** — stage counts across all 8 lifecycle phases (`Stable`, `Maintenance`, `Beta`, `Development`, `Experimental`, `Planned`, `Idea`, `ARCHIVED`) and item lists.
2. **GitHub Project #2 (`Nyrui - Development`)** — completed vs. total roadmap issues for execution velocity.
3. **Public Repositories & Tags** — repository metadata, latest version tags, and total tagged releases across the open-source ecosystem.

## Outputs

- [`assets/kpi-dashboard.svg`](../assets/kpi-dashboard.svg)
- [`assets/pipeline-progress.svg`](../assets/pipeline-progress.svg)
- [`data/snapshot.json`](../data/snapshot.json)
- Auto-updated sections in [`README.md`](../README.md) (`PIPELINE_SUMMARY` and `REPO_ECOSYSTEM`)

## Local Usage

```bash
# Live sync from GitHub (requires internet access; zero third-party Python dependencies)
python3 scripts/sync_dashboard.py

# Re-render SVGs and README offline from the saved snapshot
python3 scripts/sync_dashboard.py --from-snapshot data/snapshot.json
```

## GitHub Actions Configuration

The workflow in [`.github/workflows/sync-dashboard.yml`](../.github/workflows/sync-dashboard.yml) runs daily at `06:00 UTC` and on manual `workflow_dispatch`.

- **Zero-secret mode (default):** Works out of the box for public projects and repositories.
- **Optional `PROJECTS_TOKEN` secret:** Add a fine-grained or classic Personal Access Token with `read:project` scope under **Settings → Secrets and variables → Actions → `PROJECTS_TOKEN`** to use the official GitHub GraphQL Projects v2 API (recommended if you ever exceed 100 items or make a project private).
