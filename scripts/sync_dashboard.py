#!/usr/bin/env python3
"""Sync Nyverune GitHub profile KPIs, pipeline SVGs, and README sections.

Data sources:
  1. GitHub Project #1 ("Nyverune - Projects Pipeline") via GraphQL (when
     PROJECTS_TOKEN is provided) or public Memex HTML fallback.
  2. GitHub Project #2 ("Nyrui - Development") for engineering velocity KPIs.
  3. GitHub REST API for public ecosystem repositories and tagged releases.

Usage:
  python3 scripts/sync_dashboard.py
  python3 scripts/sync_dashboard.py --from-snapshot data/snapshot.json
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ECOSYSTEM_PATH = ROOT / "data" / "ecosystem.json"
SNAPSHOT_PATH = ROOT / "data" / "snapshot.json"
README_PATH = ROOT / "README.md"
KPI_SVG_PATH = ROOT / "assets" / "kpi-dashboard.svg"
PIPELINE_SVG_PATH = ROOT / "assets" / "pipeline-progress.svg"

USER_AGENT = "nyverune-profile-sync/1.0"

# Official Nyverune Brand Tokens (from nyverune/brand/tokens/json/nyverune.json)
TOKENS = {
    "background": "#100D16",
    "foreground": "#F6F0FC",
    "surface": "#181224",
    "surface_muted": "#21182B",
    "primary": "#A855F7",
    "secondary": "#FF5CB8",
    "accent": "#C084FC",
    "muted": "#8B8297",
    "selection": "#4C3268",
    "border": "#2E2242",
    "error": "#FF5C72",
    "warning": "#FFC36B",
    "success": "#75D6A3",
    "info": "#72B7FF",
}

# Lifecycle order from highest maturity to backlog/archived
STAGE_ORDER = [
    "Stable",
    "Maintenance",
    "Beta",
    "Development",
    "Experimental",
    "Planned",
    "Idea",
    "ARCHIVED",
]

STAGE_STYLE = {
    "Stable": {"label": "Stable", "color": TOKENS["success"]},
    "Maintenance": {"label": "Maintenance", "color": TOKENS["secondary"]},
    "Beta": {"label": "Beta", "color": TOKENS["warning"]},
    "Development": {"label": "Development", "color": TOKENS["primary"]},
    "Experimental": {"label": "Experimental", "color": TOKENS["accent"]},
    "Planned": {"label": "Planned", "color": TOKENS["info"]},
    "Idea": {"label": "Idea", "color": TOKENS["selection"]},
    "ARCHIVED": {"label": "Archived", "color": TOKENS["error"]},
}


def http_request(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = 25,
) -> str:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_project_graphql(
    username: str, project_number: int, token: str
) -> dict[str, Any]:
    query = """
    query($login: String!, $number: Int!, $cursor: String) {
      user(login: $login) {
        projectV2(number: $number) {
          title
          shortDescription
          number
          url
          field(name: "Status") {
            ... on ProjectV2SingleSelectField {
              options {
                name
              }
            }
          }
          items(first: 100, after: $cursor) {
            totalCount
            pageInfo {
              hasNextPage
              endCursor
            }
            nodes {
              type
              fieldValueByName(name: "Status") {
                ... on ProjectV2ItemFieldSingleSelectValue {
                  name
                }
              }
              content {
                ... on DraftIssue {
                  title
                }
                ... on Issue {
                  title
                  url
                  state
                  repository {
                    nameWithOwner
                  }
                }
                ... on PullRequest {
                  title
                  url
                  state
                  repository {
                    nameWithOwner
                  }
                }
              }
            }
          }
        }
      }
    }
    """
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    cursor: str | None = None
    items: list[dict[str, Any]] = []
    status_options: list[str] = []
    title = ""
    description = ""
    total_count = 0

    while True:
        payload = json.dumps(
            {
                "query": query,
                "variables": {
                    "login": username,
                    "number": project_number,
                    "cursor": cursor,
                },
            }
        ).encode("utf-8")
        raw = http_request(
            "https://api.github.com/graphql", headers=headers, body=payload
        )
        parsed = json.loads(raw)
        if parsed.get("errors"):
            raise RuntimeError(f"GraphQL error: {parsed['errors']}")
        proj = parsed["data"]["user"]["projectV2"]
        if not proj:
            raise RuntimeError(f"Project #{project_number} not found via GraphQL")
        title = proj.get("title") or title
        description = proj.get("shortDescription") or description
        field = proj.get("field") or {}
        if field.get("options") and not status_options:
            status_options = [o["name"] for o in field["options"]]

        conn = proj["items"]
        total_count = conn.get("totalCount", total_count)
        for node in conn.get("nodes", []):
            content = node.get("content") or {}
            status_val = (node.get("fieldValueByName") or {}).get("name") or "No Status"
            repo = (content.get("repository") or {}).get("nameWithOwner")
            items.append(
                {
                    "title": content.get("title") or "Untitled",
                    "status": status_val,
                    "type": node.get("type"),
                    "state": content.get("state"),
                    "repo": repo,
                    "url": content.get("url"),
                }
            )
        page_info = conn.get("pageInfo") or {}
        if not page_info.get("hasNextPage"):
            break
        cursor = page_info.get("endCursor")

    stage_counts: dict[str, int] = {opt: 0 for opt in status_options}
    for it in items:
        st = it["status"]
        stage_counts[st] = stage_counts.get(st, 0) + 1

    return {
        "number": project_number,
        "title": title,
        "description": description,
        "url": f"https://github.com/users/{username}/projects/{project_number}",
        "total_count": total_count or len(items),
        "stage_counts": stage_counts,
        "items": items,
        "source": "graphql",
    }


def fetch_project_public_html(username: str, project_number: int) -> dict[str, Any]:
    url = f"https://github.com/users/{username}/projects/{project_number}"
    page = http_request(url, headers={"Accept": "text/html"})

    scripts: dict[str, str] = {}
    for m in re.finditer(
        r'<script[^>]*id="([^"]+)"[^>]*>(.*?)</script>', page, re.DOTALL
    ):
        scripts[m.group(1)] = m.group(2).strip()

    if "memex-data" not in scripts:
        raise RuntimeError(
            f"Could not find memex-data in {url}. Ensure the project is public or set PROJECTS_TOKEN."
        )

    meta = json.loads(scripts["memex-data"])
    col_map: dict[str, str] = {}
    opt_map: dict[str, str] = {}
    status_options: list[str] = []

    if "memex-columns-data" in scripts:
        for col in json.loads(scripts["memex-columns-data"]):
            cid = str(col["id"])
            col_map[cid] = col["name"]
            opts = (col.get("settings") or {}).get("options", [])
            for opt in opts:
                opt_map[opt["id"]] = opt["name"]
            if col["name"] == "Status":
                status_options = [o["name"] for o in opts]

    stage_counts: dict[str, int] = {opt: 0 for opt in status_options}
    items: list[dict[str, Any]] = []
    total_count = 0

    if "memex-paginated-items-data" in scripts:
        raw = json.loads(scripts["memex-paginated-items-data"])
        total_count = (raw.get("totalCount") or {}).get("value", 0)
        for group in (raw.get("groups") or {}).get("nodes", []):
            gval = group.get("groupValue")
            gcnt = (group.get("totalCount") or {}).get("value", 0)
            if gval is not None:
                stage_counts[gval] = gcnt

        raw_nodes: list[dict[str, Any]] = []
        if "groupedItems" in raw:
            for g in raw["groupedItems"]:
                raw_nodes.extend(g.get("nodes", []))
        elif "nodes" in raw:
            raw_nodes = raw["nodes"]

        for node in raw_nodes:
            vals: dict[str, Any] = {}
            for cv in node.get("memexProjectColumnValues", []):
                cname = col_map.get(str(cv["memexProjectColumnId"]), "")
                val = cv.get("value")
                if isinstance(val, dict):
                    if "title" in val:
                        t = val["title"]
                        vals[cname] = t.get("raw", t) if isinstance(t, dict) else t
                    elif "id" in val and val["id"] in opt_map:
                        vals[cname] = opt_map[val["id"]]
                    elif "nameWithOwner" in val:
                        vals[cname] = val["nameWithOwner"]
                elif val is not None:
                    vals[cname] = val

            items.append(
                {
                    "title": vals.get("Title") or "Untitled",
                    "status": vals.get("Status") or "No Status",
                    "type": node.get("contentType"),
                    "state": node.get("state"),
                    "repo": vals.get("Repository"),
                    "url": (node.get("content") or {}).get("url"),
                }
            )

    if not total_count:
        total_count = sum(stage_counts.values()) or len(items)

    return {
        "number": project_number,
        "title": meta.get("title") or f"Project #{project_number}",
        "description": meta.get("shortDescription") or "",
        "url": url,
        "total_count": total_count,
        "stage_counts": stage_counts,
        "items": items,
        "source": "public-html",
    }


def fetch_project(
    username: str, project_number: int, projects_token: str | None
) -> dict[str, Any]:
    if projects_token:
        try:
            return fetch_project_graphql(username, project_number, projects_token)
        except Exception as exc:
            print(
                f"[warn] GraphQL fetch for project #{project_number} failed ({exc}); "
                "falling back to public HTML.",
                file=sys.stderr,
            )
    return fetch_project_public_html(username, project_number)


def fetch_repos_and_tags(
    username: str, api_token: str | None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    headers = {"Accept": "application/vnd.github+json"}
    if api_token:
        headers["Authorization"] = f"Bearer {api_token}"

    user_raw = http_request(f"https://api.github.com/users/{username}", headers=headers)
    user = json.loads(user_raw)

    repos_raw = http_request(
        f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated",
        headers=headers,
    )
    repos = json.loads(repos_raw)

    results: list[dict[str, Any]] = []
    for r in repos:
        if r.get("private") or r.get("fork"):
            continue
        name = r["name"]
        tags: list[str] = []
        if name.lower() != username.lower():
            try:
                tags_raw = http_request(
                    f"https://api.github.com/repos/{username}/{name}/tags?per_page=100",
                    headers=headers,
                )
                tags = [t["name"] for t in json.loads(tags_raw)]
            except urllib.error.HTTPError as exc:
                print(
                    f"[warn] Failed to fetch tags for {username}/{name}: {exc}",
                    file=sys.stderr,
                )
        results.append(
            {
                "name": name,
                "full_name": r["full_name"],
                "html_url": r["html_url"],
                "description": r.get("description") or "",
                "language": r.get("language") or "Multi",
                "stars": r.get("stargazers_count", 0),
                "forks": r.get("forks_count", 0),
                "open_issues": r.get("open_issues_count", 0),
                "license": (r.get("license") or {}).get("spdx_id"),
                "pushed_at": r.get("pushed_at") or "",
                "archived": bool(r.get("archived")),
                "tags": tags,
                "latest_tag": tags[0] if tags else None,
            }
        )

    profile = {
        "login": user.get("login", username),
        "name": user.get("name") or "Nyverune",
        "bio": user.get("bio") or "",
        "public_repos": user.get("public_repos", len(results)),
        "followers": user.get("followers", 0),
    }
    return profile, results


def truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def compute_metrics(snapshot: dict[str, Any], ecosystem: dict[str, Any]) -> dict[str, Any]:
    pipeline = snapshot["pipeline_project"]
    velocity = snapshot.get("velocity_project") or {}
    repos = snapshot.get("repos") or []
    username = ecosystem.get("username", "nyverune")

    counts = pipeline.get("stage_counts") or {}
    stable = int(counts.get("Stable", 0))
    maintenance = int(counts.get("Maintenance", 0))
    beta = int(counts.get("Beta", 0))
    development = int(counts.get("Development", 0))
    experimental = int(counts.get("Experimental", 0))
    planned = int(counts.get("Planned", 0))
    idea = int(counts.get("Idea", 0))
    archived = int(counts.get("ARCHIVED", 0))

    total_pipeline = int(pipeline.get("total_count") or sum(counts.values()))
    active_denominator = max(total_pipeline - archived, 1)
    shipped = stable + maintenance
    in_flight = experimental + development + beta
    shipped_pct = round((shipped / active_denominator) * 100, 1)

    eco_repos = [r for r in repos if r["name"].lower() != username.lower() and not r.get("archived")]
    total_tags = sum(len(r.get("tags") or []) for r in eco_repos)
    total_stars = sum(int(r.get("stars", 0)) for r in repos)
    published_crates = ecosystem.get("published_crates") or []

    # Most recently pushed tagged repository
    tagged_repos = [r for r in eco_repos if r.get("latest_tag")]
    tagged_repos.sort(key=lambda r: r.get("pushed_at", ""), reverse=True)
    if tagged_repos:
        latest_repo = tagged_repos[0]
        latest_release = f"{latest_repo['name']} {latest_repo['latest_tag']}"
    else:
        latest_release = "Active development"

    v_counts = velocity.get("stage_counts") or {}
    v_total = int(velocity.get("total_count") or sum(v_counts.values()) or 0)
    v_done = int(v_counts.get("DONE", 0))
    v_pct = round((v_done / v_total) * 100, 1) if v_total else 0.0

    repo_by_full = {r["full_name"]: r for r in repos}

    return {
        "total_pipeline": total_pipeline,
        "active_denominator": active_denominator,
        "shipped": shipped,
        "stable": stable,
        "maintenance": maintenance,
        "beta": beta,
        "development": development,
        "experimental": experimental,
        "in_flight": in_flight,
        "planned": planned,
        "idea": idea,
        "archived": archived,
        "shipped_pct": shipped_pct,
        "eco_repos": eco_repos,
        "eco_repos_count": len(eco_repos),
        "total_tags": total_tags,
        "total_stars": total_stars,
        "crates_count": len(published_crates),
        "published_crates": published_crates,
        "latest_release": latest_release,
        "velocity_done": v_done,
        "velocity_total": v_total,
        "velocity_pct": v_pct,
        "repo_by_full": repo_by_full,
        "stage_counts": counts,
    }


def render_kpi_svg(
    snapshot: dict[str, Any], metrics: dict[str, Any]
) -> str:
    synced_date = snapshot.get("synced_at", "")[:10] or "unknown"
    t = TOKENS

    # Card 1: Shipped / Stable progress bar width (max 244)
    bar_w = 244
    shipped_w = max(8, round(bar_w * min(metrics["shipped_pct"], 100.0) / 100.0))

    # Card 2: In-flight + Planned + Idea bar widths
    denom = max(metrics["active_denominator"], 1)
    c2_inflight_w = round(bar_w * (metrics["in_flight"] / denom))
    c2_planned_w = max(8, round(bar_w * (metrics["planned"] / denom))) if metrics["planned"] else 0
    c2_idea_w = max(0, bar_w - c2_inflight_w - c2_planned_w)
    next_up_total = metrics["in_flight"] + metrics["planned"]

    # Card 3: Open-source ecosystem
    crates_label = " · ".join(metrics["published_crates"]) if metrics["published_crates"] else "open source"

    # Card 4: Delivery Velocity
    v_bar_w = round(bar_w * min(metrics["velocity_pct"], 100.0) / 100.0) if metrics["velocity_total"] else 0

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 252" width="1280" height="252" fill="none">
  <defs>
    <linearGradient id="kpi-bg" x1="0" y1="0" x2="1280" y2="252" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#140F1E"/>
      <stop offset="100%" stop-color="{t['background']}"/>
    </linearGradient>
    <clipPath id="kpi-c2-bar-clip">
      <rect x="20" y="96" width="{bar_w}" height="8" rx="4"/>
    </clipPath>
  </defs>

  <!-- Outer Canvas -->
  <rect width="1280" height="252" rx="16" fill="url(#kpi-bg)"/>
  <rect x="1" y="1" width="1278" height="250" rx="15" stroke="{t['border']}" stroke-width="1.5"/>

  <!-- Header Bar -->
  <text x="48" y="42" font-family="ui-monospace, 'JetBrains Mono', SFMono-Regular, Menlo, monospace" font-size="14" font-weight="700" fill="{t['secondary']}">▸</text>
  <text x="66" y="42" font-family="ui-monospace, 'JetBrains Mono', SFMono-Regular, Menlo, monospace" font-size="14" font-weight="700" fill="{t['foreground']}" letter-spacing="1.6">ECOSYSTEM KPIs</text>
  <text x="1232" y="42" text-anchor="end" font-family="ui-monospace, 'JetBrains Mono', SFMono-Regular, Menlo, monospace" font-size="12" fill="{t['muted']}">synced {esc(synced_date)} · projects/1</text>
  <line x1="48" y1="58" x2="1232" y2="58" stroke="{t['border']}" stroke-width="1"/>

  <!-- Card 1: Shipped / Stable -->
  <g transform="translate(48, 76)">
    <rect width="284" height="148" rx="12" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
    <circle cx="24" cy="28" r="4" fill="{t['success']}"/>
    <text x="36" y="32" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11" font-weight="600" fill="{t['muted']}" letter-spacing="1.1">SHIPPED &amp; STABLE</text>
    <text x="20" y="76" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="34" font-weight="700" fill="{t['foreground']}">{metrics['shipped']}<tspan dx="4" font-size="18" fill="{t['muted']}">/ {metrics['active_denominator']}</tspan></text>
    <text x="264" y="74" text-anchor="end" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="14" font-weight="700" fill="{t['success']}">{metrics['shipped_pct']}%</text>
    <rect x="20" y="96" width="{bar_w}" height="8" rx="4" fill="{t['surface_muted']}"/>
    <rect x="20" y="96" width="{shipped_w}" height="8" rx="4" fill="{t['success']}"/>
    <text x="20" y="128" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="12" fill="{t['muted']}">✓ {metrics['stable']} stable · {metrics['maintenance']} maintenance</text>
  </g>

  <!-- Card 2: Active & Planned -->
  <g transform="translate(348, 76)">
    <rect width="284" height="148" rx="12" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
    <circle cx="24" cy="28" r="4" fill="{t['info']}"/>
    <text x="36" y="32" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11" font-weight="600" fill="{t['muted']}" letter-spacing="1.1">NEXT IN PIPELINE</text>
    <text x="20" y="76" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="34" font-weight="700" fill="{t['foreground']}">{next_up_total}<tspan dx="6" font-size="14" fill="{t['info']}">queued</tspan></text>
    <text x="264" y="74" text-anchor="end" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="13" font-weight="600" fill="{t['muted']}">+{metrics['idea']} ideas</text>
    <rect x="20" y="96" width="{bar_w}" height="8" rx="4" fill="{t['surface_muted']}"/>
    <g clip-path="url(#kpi-c2-bar-clip)">
      <rect x="20" y="96" width="{c2_inflight_w}" height="8" fill="{t['primary']}"/>
      <rect x="{20 + c2_inflight_w}" y="96" width="{c2_planned_w}" height="8" fill="{t['info']}"/>
      <rect x="{20 + c2_inflight_w + c2_planned_w}" y="96" width="{c2_idea_w}" height="8" fill="{t['selection']}" opacity="0.65"/>
    </g>
    <text x="20" y="128" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="12" fill="{t['muted']}">{metrics['in_flight']} active · {metrics['planned']} planned · {metrics['idea']} R&amp;D</text>
  </g>

  <!-- Card 3: Open-Source Footprint -->
  <g transform="translate(648, 76)">
    <rect width="284" height="148" rx="12" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
    <circle cx="24" cy="28" r="4" fill="{t['accent']}"/>
    <text x="36" y="32" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11" font-weight="600" fill="{t['muted']}" letter-spacing="1.1">OPEN-SOURCE RELEASES</text>
    <text x="20" y="76" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="34" font-weight="700" fill="{t['foreground']}">{metrics['total_tags']}<tspan dx="6" font-size="14" fill="{t['accent']}">tags</tspan></text>
    <text x="264" y="74" text-anchor="end" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="13" font-weight="600" fill="{t['muted']}">{metrics['eco_repos_count']} repos</text>
    <rect x="20" y="92" width="114" height="20" rx="5" fill="{t['surface_muted']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="77" y="106" text-anchor="middle" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="10.5" fill="{t['accent']}">{metrics['crates_count']} crates.io</text>
    <rect x="142" y="92" width="122" height="20" rx="5" fill="{t['surface_muted']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="203" y="106" text-anchor="middle" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="10.5" fill="{t['foreground']}">{esc(truncate(crates_label, 15))}</text>
    <text x="20" y="128" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="12" fill="{t['muted']}">100% open source · MIT / Apache-2.0</text>
  </g>

  <!-- Card 4: Delivery Velocity -->
  <g transform="translate(948, 76)">
    <rect width="284" height="148" rx="12" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
    <circle cx="24" cy="28" r="4" fill="{t['secondary']}"/>
    <text x="36" y="32" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11" font-weight="600" fill="{t['muted']}" letter-spacing="1.1">ROADMAP EXECUTION</text>
    <text x="20" y="76" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="34" font-weight="700" fill="{t['foreground']}">{metrics['velocity_done']}<tspan dx="4" font-size="18" fill="{t['muted']}">/ {metrics['velocity_total']}</tspan></text>
    <text x="264" y="74" text-anchor="end" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="14" font-weight="700" fill="{t['primary']}">{metrics['velocity_pct']:.0f}%</text>
    <rect x="20" y="96" width="{bar_w}" height="8" rx="4" fill="{t['surface_muted']}"/>
    <rect x="20" y="96" width="{v_bar_w}" height="8" rx="4" fill="{t['primary']}"/>
    <text x="20" y="128" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="12" fill="{t['muted']}">Latest: <tspan fill="{t['foreground']}">{esc(truncate(metrics['latest_release'], 24))}</tspan></text>
  </g>
</svg>
"""


def render_pipeline_svg(
    snapshot: dict[str, Any], metrics: dict[str, Any], ecosystem: dict[str, Any]
) -> str:
    t = TOKENS
    pipeline = snapshot["pipeline_project"]
    counts = metrics["stage_counts"]
    total = max(metrics["total_pipeline"], 1)
    project_links = ecosystem.get("project_links") or {}
    repo_by_full = metrics["repo_by_full"]

    # Stacked horizontal bar geometry: x=48, y=76, width=1184, height=16
    bar_x = 48
    bar_y = 76
    bar_total_w = 1184
    bar_h = 16

    segments_svg: list[str] = []
    curr_x = float(bar_x)
    non_zero_stages = [s for s in STAGE_ORDER if counts.get(s, 0) > 0]
    for idx, stage in enumerate(non_zero_stages):
        cnt = counts.get(stage, 0)
        if idx == len(non_zero_stages) - 1:
            seg_w = max(0.0, (bar_x + bar_total_w) - curr_x)
        else:
            seg_w = (cnt / total) * bar_total_w
        color = STAGE_STYLE[stage]["color"]
        segments_svg.append(
            f'    <rect x="{curr_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" fill="{color}"/>'
        )
        curr_x += seg_w

    # Left panel: 8 stage rows
    left_rows: list[str] = []
    max_stage_bar = 250
    for idx, stage in enumerate(STAGE_ORDER):
        cnt = int(counts.get(stage, 0))
        pct = (cnt / total) * 100.0
        style = STAGE_STYLE[stage]
        y = 160 + idx * 24
        fill_w = max(4, round(max_stage_bar * (cnt / total))) if cnt > 0 else 0
        label_color = t["foreground"] if cnt > 0 else t["muted"]
        if cnt == 0:
            count_color = t["muted"]
        elif stage == "Idea":
            count_color = t["foreground"]
        else:
            count_color = style["color"]

        left_rows.append(
            f"""    <circle cx="72" cy="{y - 4}" r="4" fill="{style['color']}" opacity="{1.0 if cnt > 0 else 0.45}"/>
    <text x="86" y="{y}" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="12" fill="{label_color}">{esc(style['label'])}</text>
    <rect x="206" y="{y - 9}" width="{max_stage_bar}" height="8" rx="4" fill="{t['surface_muted']}"/>
    <rect x="206" y="{y - 9}" width="{fill_w}" height="8" rx="4" fill="{style['color']}"/>
    <text x="536" y="{y}" text-anchor="end" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="12" font-weight="700" fill="{count_color}">{cnt}</text>
    <text x="602" y="{y}" text-anchor="end" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11.5" fill="{t['muted']}">{pct:4.1f}%</text>"""
        )

    # Right panel: Shipped (Stable + Maintenance) & Up Next (In-Flight + Planned)
    items = pipeline.get("items") or []
    shipped_items = [it for it in items if it.get("status") in ("Stable", "Maintenance")]
    up_next_items = [
        it
        for it in items
        if it.get("status") in ("Beta", "Development", "Experimental", "Planned")
    ]
    # Sort up_next by maturity (Beta -> Development -> Experimental -> Planned)
    up_next_rank = {"Beta": 0, "Development": 1, "Experimental": 2, "Planned": 3}
    up_next_items.sort(key=lambda x: up_next_rank.get(x.get("status", ""), 9))

    right_rows: list[str] = []
    # Shipped rows (up to 5)
    for idx, it in enumerate(shipped_items[:5]):
        title = it["title"]
        meta = project_links.get(title) or {}
        display_name = meta.get("short_name") or title
        repo_full = it.get("repo") or meta.get("repo")
        tag_label = "stable"
        if repo_full and repo_full in repo_by_full:
            rinfo = repo_by_full[repo_full]
            if rinfo.get("latest_tag"):
                tag_label = f"{rinfo['name']} · {rinfo['latest_tag']}"
            else:
                tag_label = rinfo["name"]
        y = 162 + idx * 22
        right_rows.append(
            f"""    <text x="676" y="{y}" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="12" fill="{t['success']}">✓</text>
    <text x="694" y="{y}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="12.5" font-weight="500" fill="{t['foreground']}">{esc(truncate(display_name, 30))}</text>
    <text x="1208" y="{y}" text-anchor="end" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11.5" fill="{t['muted']}">{esc(truncate(tag_label, 24))}</text>"""
        )

    # Up Next rows (up to 3)
    up_next_start_y = 308
    for idx, it in enumerate(up_next_items[:3]):
        title = it["title"]
        st = it.get("status", "Planned")
        st_color = STAGE_STYLE.get(st, {"color": t["info"]})["color"]
        y = up_next_start_y + idx * 22
        right_rows.append(
            f"""    <text x="676" y="{y}" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="12" fill="{t['secondary']}">▸</text>
    <text x="694" y="{y}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="12.5" font-weight="500" fill="{t['foreground']}">{esc(truncate(title, 34))}</text>
    <text x="1208" y="{y}" text-anchor="end" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11.5" font-weight="600" fill="{st_color}">{esc(st.upper())}</text>"""
        )

    if not up_next_items:
        right_rows.append(
            f"""    <text x="676" y="{up_next_start_y}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="12" fill="{t['muted']}">No active or planned items currently queued.</text>"""
        )

    pill_text = f"{metrics['shipped']}/{metrics['active_denominator']} SHIPPED · {metrics['shipped_pct']}%"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 392" width="1280" height="392" fill="none">
  <defs>
    <linearGradient id="pipe-bg" x1="0" y1="0" x2="1280" y2="392" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#140F1E"/>
      <stop offset="100%" stop-color="{t['background']}"/>
    </linearGradient>
    <clipPath id="pipe-bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_total_w}" height="{bar_h}" rx="8"/>
    </clipPath>
  </defs>

  <!-- Outer Canvas -->
  <rect width="1280" height="392" rx="16" fill="url(#pipe-bg)"/>
  <rect x="1" y="1" width="1278" height="390" rx="15" stroke="{t['border']}" stroke-width="1.5"/>

  <!-- Header Bar -->
  <text x="48" y="42" font-family="ui-monospace, 'JetBrains Mono', SFMono-Regular, Menlo, monospace" font-size="14" font-weight="700" fill="{t['secondary']}">▸</text>
  <text x="66" y="42" font-family="ui-monospace, 'JetBrains Mono', SFMono-Regular, Menlo, monospace" font-size="14" font-weight="700" fill="{t['foreground']}" letter-spacing="1.6">PROJECTS PIPELINE</text>
  <text x="260" y="42" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="12" fill="{t['muted']}">{esc(pipeline.get('title', 'Nyverune - Projects Pipeline'))}</text>

  <!-- Right Completion Pill -->
  <rect x="1032" y="23" width="200" height="26" rx="6" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="1132" y="40" text-anchor="middle" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11.5" font-weight="700" fill="{t['success']}">{esc(pill_text)}</text>

  <line x1="48" y1="58" x2="1232" y2="58" stroke="{t['border']}" stroke-width="1"/>

  <!-- Stacked Lifecycle Progress Bar -->
  <rect x="{bar_x}" y="{bar_y}" width="{bar_total_w}" height="{bar_h}" rx="8" fill="{t['surface_muted']}"/>
  <g clip-path="url(#pipe-bar-clip)">
{chr(10).join(segments_svg)}
  </g>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_total_w}" height="{bar_h}" rx="8" stroke="{t['border']}" stroke-width="1"/>

  <!-- Left Panel: Stage Breakdown -->
  <rect x="48" y="110" width="580" height="258" rx="12" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="68" y="136" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11" font-weight="700" fill="{t['muted']}" letter-spacing="1.2">LIFECYCLE STAGE DISTRIBUTION ({metrics['total_pipeline']} TOTAL)</text>
  <line x1="68" y1="146" x2="608" y2="146" stroke="{t['border']}" stroke-width="1"/>
{chr(10).join(left_rows)}

  <!-- Right Panel: Shipped & Up Next -->
  <rect x="652" y="110" width="580" height="258" rx="12" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="676" y="136" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11" font-weight="700" fill="{t['success']}" letter-spacing="1.2">SHIPPED PROJECTS (STABLE)</text>
  <line x1="676" y1="146" x2="1208" y2="146" stroke="{t['border']}" stroke-width="1"/>

  <text x="676" y="284" font-family="ui-monospace, 'JetBrains Mono', monospace" font-size="11" font-weight="700" fill="{t['info']}" letter-spacing="1.2">UP NEXT (ACTIVE &amp; PLANNED)</text>
  <line x1="676" y1="292" x2="1208" y2="292" stroke="{t['border']}" stroke-width="1"/>
{chr(10).join(right_rows)}
</svg>
"""


def render_pipeline_markdown(
    snapshot: dict[str, Any], metrics: dict[str, Any], ecosystem: dict[str, Any]
) -> str:
    items = snapshot["pipeline_project"].get("items") or []
    project_links = ecosystem.get("project_links") or {}
    repo_by_full = metrics["repo_by_full"]
    idea_categories = ecosystem.get("idea_categories") or {}

    shipped = [it for it in items if it.get("status") in ("Stable", "Maintenance")]
    active_and_planned = [
        it
        for it in items
        if it.get("status") in ("Beta", "Development", "Experimental", "Planned")
    ]
    ideas = [it for it in items if it.get("status") == "Idea"]

    lines: list[str] = []

    # Active & Planned Table
    lines.append("### Active & Planned")
    lines.append("")
    if active_and_planned:
        lines.append("| Project | Stage | Category | Focus |")
        lines.append("| :--- | :---: | :--- | :--- |")
        rank = {"Beta": 0, "Development": 1, "Experimental": 2, "Planned": 3}
        for it in sorted(
            active_and_planned, key=lambda x: rank.get(x.get("status", ""), 9)
        ):
            title = it["title"]
            meta = project_links.get(title) or {}
            repo = it.get("repo") or meta.get("repo")
            name_cell = f"[**{title}**](https://github.com/{repo})" if repo else f"**{title}**"
            stage = f"`{it.get('status', 'Planned')}`"
            cat = meta.get("category") or "Open Source"
            summary = meta.get("summary") or "Tracked in the public Nyverune Projects Pipeline."
            lines.append(f"| {name_cell} | {stage} | {cat} | {summary} |")
    else:
        lines.append("_All active items shipped — check the R&D backlog below._")
    lines.append("")

    # R&D Horizon (Ideas) collapsible
    lines.append(
        f"<details>\n<summary><strong>R&amp;D Horizon — {len(ideas)} Open-Source Concepts in Backlog</strong> (click to expand)</summary>\n"
    )
    assigned: set[str] = set()
    idea_titles = [it["title"] for it in ideas]
    idea_set = set(idea_titles)

    lines.append("| Track | Concepts |")
    lines.append("| :--- | :--- |")
    for track, members in idea_categories.items():
        present = [m for m in members if m in idea_set]
        if present:
            assigned.update(present)
            formatted = " · ".join(f"`{m}`" for m in present)
            lines.append(f"| **{track}** | {formatted} |")

    unassigned = [t for t in idea_titles if t not in assigned]
    if unassigned:
        formatted = " · ".join(f"`{m}`" for m in unassigned)
        lines.append(f"| **Exploration** | {formatted} |")

    lines.append("")
    lines.append(
        f"Tracked live on [**Nyverune — Projects Pipeline**]({snapshot['pipeline_project']['url']})."
    )
    lines.append("</details>")
    return "\n".join(lines)


def render_repos_markdown(
    metrics: dict[str, Any], ecosystem: dict[str, Any]
) -> str:
    repo_meta = ecosystem.get("repo_metadata") or {}
    eco_repos = metrics["eco_repos"]

    # Preferred showcase order, followed by any newly created public repos
    preferred = ["nyrui", "nysh", "nyverune-corne", "dotfiles", "brand"]
    order_map = {name: i for i, name in enumerate(preferred)}
    ordered = sorted(
        eco_repos,
        key=lambda r: (order_map.get(r["name"], 99), r["name"].lower()),
    )

    lines = [
        "| Repository | Category | Stack | Latest | Overview |",
        "| :--- | :--- | :--- | :---: | :--- |",
    ]
    for r in ordered:
        name = r["name"]
        meta = repo_meta.get(name) or {}
        cat = meta.get("category") or "Open Source"
        stack = meta.get("stack") or r.get("language") or "Multi"
        latest = f"`{r['latest_tag']}`" if r.get("latest_tag") else "`main`"
        desc = meta.get("summary") or r.get("description") or "Open-source Nyverune project."
        crate = meta.get("crate")
        repo_link = f"[**`{name}`**]({r['html_url']})"
        if crate:
            repo_link += f" ([crate]({crate}))"
        lines.append(f"| {repo_link} | {cat} | {stack} | {latest} | {desc} |")
    return "\n".join(lines)


def replace_marker_block(text: str, marker: str, replacement: str) -> str:
    start_tag = f"<!-- {marker}:START -->"
    end_tag = f"<!-- {marker}:END -->"
    pattern = re.compile(
        re.escape(start_tag) + r".*?" + re.escape(end_tag), re.DOTALL
    )
    new_block = f"{start_tag}\n{replacement}\n{end_tag}"
    if not pattern.search(text):
        raise RuntimeError(f"Markers {start_tag} / {end_tag} not found in README.md")
    return pattern.sub(new_block, text, count=1)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sync Nyverune GitHub profile dashboards and README."
    )
    parser.add_argument(
        "--from-snapshot",
        type=Path,
        default=None,
        help="Render assets and README from a local JSON snapshot instead of querying GitHub.",
    )
    args = parser.parse_args()

    ecosystem = json.loads(ECOSYSTEM_PATH.read_text(encoding="utf-8"))
    username = ecosystem.get("username", "nyverune")

    if args.from_snapshot:
        snapshot = json.loads(args.from_snapshot.read_text(encoding="utf-8"))
    else:
        projects_token = os.environ.get("PROJECTS_TOKEN") or None
        api_token = os.environ.get("PROJECTS_TOKEN") or os.environ.get("GITHUB_TOKEN") or None

        pipeline_proj = fetch_project(
            username, int(ecosystem.get("pipeline_project_number", 1)), projects_token
        )
        velocity_proj: dict[str, Any] = {}
        vel_num = ecosystem.get("velocity_project_number")
        if vel_num:
            try:
                velocity_proj = fetch_project(username, int(vel_num), projects_token)
            except Exception as exc:
                print(
                    f"[warn] Could not fetch velocity project #{vel_num}: {exc}",
                    file=sys.stderr,
                )

        profile, repos = fetch_repos_and_tags(username, api_token)
        snapshot = {
            "synced_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "profile": profile,
            "pipeline_project": pipeline_proj,
            "velocity_project": velocity_proj,
            "repos": repos,
        }
        SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT_PATH.write_text(
            json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    metrics = compute_metrics(snapshot, ecosystem)

    KPI_SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    KPI_SVG_PATH.write_text(render_kpi_svg(snapshot, metrics), encoding="utf-8")
    PIPELINE_SVG_PATH.write_text(
        render_pipeline_svg(snapshot, metrics, ecosystem), encoding="utf-8"
    )

    if README_PATH.exists():
        readme = README_PATH.read_text(encoding="utf-8")
        readme = replace_marker_block(
            readme,
            "PIPELINE_SUMMARY",
            render_pipeline_markdown(snapshot, metrics, ecosystem),
        )
        readme = replace_marker_block(
            readme,
            "REPO_ECOSYSTEM",
            render_repos_markdown(metrics, ecosystem),
        )
        README_PATH.write_text(readme, encoding="utf-8")

    print(
        f"Synced Nyverune dashboard: {metrics['shipped']}/{metrics['active_denominator']} shipped "
        f"({metrics['shipped_pct']}%), {metrics['eco_repos_count']} repos, "
        f"{metrics['total_tags']} tags, velocity {metrics['velocity_done']}/{metrics['velocity_total']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
