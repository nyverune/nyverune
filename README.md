<p align="center">
  <a href="https://github.com/nyverune">
    <img src="assets/hero-banner.svg" alt="Nyverune — Build beyond the known" width="100%" />
  </a>
</p>

<p align="center">
  <a href="https://github.com/nyverune/brand"><img src="https://raw.githubusercontent.com/nyverune/brand/main/assets/badges/ecosystem-nyverune.svg" alt="Ecosystem: Nyverune" /></a>
  <a href="https://github.com/users/nyverune/projects/1"><img src="assets/badges/projects-pipeline.svg" alt="Projects: Live Pipeline" /></a>
  <a href="https://crates.io/crates/nyrui"><img src="assets/badges/crates-io.svg" alt="crates.io: nyrui · nysh" /></a>
  <a href="#open-source-ecosystem"><img src="assets/badges/open-source.svg" alt="Open Source: 100%" /></a>
</p>

---

### Build beyond the known.

**Nyverune** is an independent open-source systems engineering initiative focused on **developer tools, reactive terminal frameworks, Wayland desktop environments, custom ergonomic hardware firmware, and security research**.

Every component is built in the open around a single design language — [**Nyverune Brand**](https://github.com/nyverune/brand) — uniting terminals, native Linux shells, web interfaces, and physical hardware under one coherent architecture.

---

## Ecosystem KPIs

<p align="center">
  <a href="https://github.com/users/nyverune/projects/1">
    <img src="assets/kpi-dashboard.svg" alt="Nyverune Ecosystem KPIs" width="100%" />
  </a>
</p>

---

## Projects Pipeline & Progress

Tracked publicly on [**Nyverune — Projects Pipeline**](https://github.com/users/nyverune/projects/1) and synced automatically via GitHub Actions.

<p align="center">
  <a href="https://github.com/users/nyverune/projects/1">
    <img src="assets/pipeline-progress.svg" alt="Nyverune Projects Pipeline Progress" width="100%" />
  </a>
</p>

<!-- PIPELINE_SUMMARY:START -->
### Active & Planned

| Project | Stage | Category | Focus |
| :--- | :---: | :--- | :--- |
| **Local Storage Designer** | `Experimental` | Open Source | Tracked in the public Nyverune Projects Pipeline. |
| **Nyverune Minecraft Toolkit** | `Planned` | Open Source | Tracked in the public Nyverune Projects Pipeline. |

<details>
<summary><strong>R&amp;D Horizon — 14 Open-Source Concepts in Backlog</strong> (click to expand)</summary>

| Track | Concepts |
| :--- | :--- |
| **Systems & Languages** | `NyveruneOS` · `Nyverune Low-Level Language` · `Module 7` |
| **Developer Tools** | `Project Manager TUI` · `NyRequest — Source-Aware API Client` · `NyControl — Remote Control & Approval Platform` · `Nyverune Development Browser` |
| **Web & Frameworks** | `Nyverune Website` · `Nyverune Web Components` · `Nyverune Web Framework` · `Nyverune ORM` · `Multi-Backend Application Framework` |
| **Platforms & Explorations** | `Nyverune Mobile` · `Nyverune Embodiment` |

Tracked live on [**Nyverune — Projects Pipeline**](https://github.com/users/nyverune/projects/1).
</details>
<!-- PIPELINE_SUMMARY:END -->

---

## Open-Source Ecosystem

Every shipped repository is public, composable, and engineered for daily production use:

<!-- REPO_ECOSYSTEM:START -->
| Repository | Category | Stack | Latest | Overview |
| :--- | :--- | :--- | :---: | :--- |
| [**`nyrui`**](https://github.com/nyverune/nyrui) ([crate](https://crates.io/crates/nyrui)) | TUI / CLI Framework | Rust (Edition 2024) | `v0.3.1` | Declarative, component-based TUI & dual-interface (TUI + CLI) framework with generational arena & fine-grained signals. |
| [**`nysh`**](https://github.com/nyverune/nysh) ([crate](https://crates.io/crates/nysh)) | SSH & Git Tooling | Rust · Nyrui | `v0.3.4` | Dual-interface SSH identity & Git repository manager for multi-account workflows. Flagship Nyrui reference app. |
| [**`nyverune-corne`**](https://github.com/nyverune/nyverune-corne) | Firmware & Hardware | QMK · C · Python | `v1.2.0` | Custom 42-key Corne (crkbd) QMK firmware with 7 layers, Neovim LSP & Mouse layers, live WPM OLED, and generated SVG layouts. |
| [**`dotfiles`**](https://github.com/nyverune/dotfiles) | Desktop Environment | Hyprland · QML · Zsh | `main` | GNU Stow-managed Arch Linux + Hyprland Wayland setup with Quickshell widgets, dynamic Pywal theming, and automated `nyvim` deployment. |
| [**`brand`**](https://github.com/nyverune/brand) | Visual Identity | SVG · CSS · TOML · Lua | `main` | Canonical Diamond Rune emblem, 14 TrueColor & ANSI fallback tokens, badges, and UI component guidelines. |
| [**`nydb`**](https://github.com/nyverune/nydb) | Open Source | Rust | `main` | Local-first open-source database designer & query workspace — visual Web ER modeler, lightweight Nyrui TUI, and modular engine drivers. |
| [**`nyscope`**](https://github.com/nyverune/nyscope) ([crate](https://crates.io/crates/nyscope)) | Code Analysis | Rust · Nyrui | `v0.2.1` | Lightweight, configurable source code size & hotspot analyzer with interactive TUI, CI gates, and token-efficient `--ai` digests. |
| [**`nyvim`**](https://github.com/nyverune/nyvim) | AI-Native Editor | Neovim · Lua | `main` | Standalone AI-native Neovim distribution integrating Antigravity CLI (`agy`), `nyscope`, `nysh`, LazyGit, LSP & Pywal theming. |
<!-- REPO_ECOSYSTEM:END -->

### How the Ecosystem Connects

```text
  nyverune/brand          Canonical Diamond Rune, 14 TrueColor/ANSI tokens & UI rules
        │
        ├──▶ nyverune/nyrui           Declarative Rust TUI + headless CLI framework
        │          ├──▶ nyverune/nysh        SSH identity & Git repository manager
        │          └──▶ nyverune/nyscope     Source code size, hotspot & --ai analyzer
        │
        ├──▶ nyverune/nyvim           AI-native Neovim distro (agy + nyscope + nysh + LazyGit)
        │
        ├──▶ nyverune/dotfiles        Arch + Hyprland + Quickshell + Pywal (deploys nyvim)
        │
        └──▶ nyverune/nyverune-corne  42-key QMK split keyboard firmware & OLED art
```

---

## Engineering Focus

| Domain | Focus Areas | Primary Stack |
| :--- | :--- | :--- |
| **Systems & TUI/CLI** | Dual-interface terminal apps, reactive runtimes, zero-`unsafe` Rust crates, developer infrastructure | Rust · Ratatui · Clap · Tokio |
| **Desktop & OS Tooling** | Minimalist Wayland compositors, reactive QML shells, declarative dotfiles, dynamic theming | Arch Linux · Hyprland · Quickshell · Neovim · Lua · Zsh |
| **Hardware & Firmware** | Ergonomic split keyboards, custom QMK layers, combos, OLED telemetry, vector diagram generators | QMK · C · RP2040 · Python |
| **Visual Systems & Security** | Cohesive design token pipelines, TrueColor-to-ANSI degradation, SSH/Git identity isolation, security research | SVG · Design Tokens · OpenSSH · Git |

---

<p align="center">
  <sub><strong>Build beyond the known</strong> · 100% open-source systems engineering by <a href="https://github.com/nyverune">Nyverune</a> · Dashboard synced via <a href="scripts/sync_dashboard.py"><code>sync_dashboard.py</code></a></sub>
</p>
