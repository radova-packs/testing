# Morgan — Complete Technical & User Guide

**Modular Arch Linux Package Repacker & Automated Pacman Repository Manager**

---

## Table of Contents

1. [Introduction](#1-introduction)
2. [How Morgan Works (Architecture Overview)](#2-how-Morgan-works-architecture-overview)
3. [Directory Structure](#3-directory-structure)
4. [Prerequisites & Initial Setup](#4-prerequisites--initial-setup)
5. [Configuring GitHub Secrets, Variables, and Pages](#5-configuring-github-secrets-variables-and-pages)
6. [Adding a New Package (Step-by-Step)](#6-adding-a-new-package-step-by-step)
7. [Complete `metadata.json` Schema Reference](#7-complete-metadatajson-schema-reference)
8. [Custom Repack Scripts (`scripts/repack.py`)](#8-custom-repack-scripts-scriptsrepackpy)
9. [Command-Line Interface (CLI) Usage](#9-command-line-interface-cli-usage)
10. [CI/CD Pipeline (GitHub Actions)](#10-cicd-pipeline-github-actions)
11. [Client Setup (Installing Packages on Arch Linux)](#11-client-setup-installing-packages-on-arch-linux)
12. [Security & Supply Chain Best Practices](#12-security--supply-chain-best-practices)
13. [Troubleshooting](#13-troubleshooting)

---

## 1. Introduction

**Morgan** is an automated system that downloads upstream Arch Linux binary packages (`.pkg.tar.zst`), modifies or customizes their contents (binaries, systemd services, assets, and configuration files), rebuilds valid Arch Linux packages using `makepkg`, signs them with GPG, and publishes them as a self-hosted **Pacman repository** powered by **GitHub Releases** and **GitHub Pages** (or a custom domain).

### Key Design Principle

> **To add or maintain a package, you only edit files inside `sources/<package-name>/`.**
> You never need to modify the Python engine (`packers/`) or GitHub Actions workflows (`.github/workflows/`).

---

## 2. How Morgan Works (Architecture Overview)

Morgan separates **package definitions** from **automation logic** and uses a **hybrid hosting model** for reliability and zero hosting cost:

```text
┌───────────────────────────┐
│  sources/<pkg>/           │  1. You define metadata.json + custom files
│  ├── metadata.json        │
│  └── assets/config/...    │
└─────────────┬─────────────┘
              │
              ▼
┌───────────────────────────┐
│  Python Engine (packers/) │  2. Downloads upstream .pkg.tar.zst
│  ├── downloader.py        │     Extracts & validates .PKGINFO (bsdtar)
│  ├── extractor.py         │     Compares versions using Arch vercmp
│  ├── repacker.py          │     Applies renames, mappings & repack.py
│  └── pkgbuild.py          │     Generates PKGBUILD & builds via makepkg
└─────────────┬─────────────┘
              │
              ▼
┌───────────────────────────┐
│  Signing & Repo Manager   │  3. Signs packages & DB with GPG
│  ├── signing.py           │     Updates Pacman DB via repo-add
│  └── repository.py        │     Enforces version retention & atomicity
└─────────────┬─────────────┘
              │
      ┌───────┴───────┐
      ▼               ▼
┌───────────┐   ┌───────────┐
│  GitHub   │   │  GitHub   │  4. Dual-endpoint distribution:
│  Releases │   │   Pages   │     • Releases = .pkg.tar.zst + .sig binaries
│ (Binaries)│   │(DB & Key) │     • Pages / Custom Domain = .db, .files, key
└───────────┘   └───────────┘
```

### Dual-Endpoint Distribution Model

| Component | Hosted On | Contents | Purpose |
| :--- | :--- | :--- | :--- |
| **Binary Storage** | **GitHub Releases** | `*.pkg.tar.zst`, `*.pkg.tar.zst.sig` | Stores large binary archives cleanly without bloating Git history. |
| **Repository Endpoint** | **GitHub Pages** or **Custom Domain** (`REPO_BASEURI`) | `Morgan.db`, `Morgan.db.sig`, `Morgan.files`, `Morgan.files.sig`, `public-key.asc` | Serves fast, lightweight Pacman database metadata and the GPG public key. |

---

## 3. Directory Structure

```text
Morgan/
├── .github/
│   └── workflows/
│       ├── builder.yml          # Parallel batch builder (2 packages per batch)
│       └── repack.yml           # Serial GPG signing, repo-add & deployment
│
├── packers/                     # Core Python automation engine
│   ├── __init__.py
│   ├── create.py                # CLI entry point & package discovery
│   ├── metadata.py              # JSON schema & path collision validator
│   ├── downloader.py            # Streaming HTTP/HTTPS downloader with retries
│   ├── extractor.py             # Safe bsdtar extraction & .PKGINFO parser
│   ├── repacker.py              # File/service/asset/config mapping engine
│   ├── pkgbuild.py              # Automatic PKGBUILD generator & makepkg runner
│   ├── repository.py            # vercmp version checker & repo-add manager
│   ├── signing.py               # Non-interactive GPG signing & verification
│   └── utils.py                 # Path traversal protection & atomic file I/O
│
├── sources/                     # Package definitions (the ONLY folder you edit)
│   ├── _template/               # Blueprint for creating new packages
│   │   ├── metadata.json.example
│   │   ├── assets/
│   │   ├── binaries/
│   │   ├── services/
│   │   ├── config/
│   │   ├── scripts/
│   │   │   └── repack.py.example
│   │   └── builder/
│   │       └── .gitignore
│   └── <package-name>/          # One folder per managed package (e.g., niri/)
│       ├── metadata.json        # Required: package configuration
│       ├── assets/              # Optional: wallpapers, icons, themes, CSS
│       ├── binaries/            # Optional: replacement or extra executables
│       ├── services/            # Optional: systemd user/system unit files
│       ├── config/              # Optional: default configuration files
│       ├── scripts/             # Optional: custom Python repack hooks
│       └── builder/             # Auto-generated: holds output PKGBUILD
│
├── repository/                  # Local staging area for Pacman DB & public key
│   ├── x86_64/
│   └── public-key.asc
│
├── build/                       # Temporary isolated build output directory
└── tests/                       # Pytest unit and integration test suite
```

---

## 4. Prerequisites & Initial Setup

### For GitHub Automation (Recommended)
You do **not** need Arch Linux installed on your daily computer if you use GitHub Actions—the workflows automatically spin up an `archlinux:base-devel` container. You only need:
1. A GitHub repository containing the Morgan codebase.
2. `gpg` (GnuPG) installed locally to generate a signing key pair once.

### For Local Development & Testing (Arch Linux)
If you want to run or test Morgan locally on an Arch Linux machine, install the required system packages:

```bash
sudo pacman -Syu --needed base-devel pacman-contrib git gnupg libarchive python python-pytest zstd sudo util-linux
```

---

## 5. Configuring GitHub Secrets, Variables, and Pages

Before running the workflows, configure your repository settings on GitHub.

### Step 5.1 — Generate a Dedicated GPG Signing Key

Run the following commands on your local machine to create a dedicated GPG key for signing your packages and repository database:

```bash
gpg --full-generate-key
```
1. Choose **ECC (sign only)** or **RSA and RSA (default)**.
2. Set key size to **4096** (if RSA) and expiration (e.g., `2y` or `0` for no expiration).
3. Enter a name (e.g., `Morgan Repository Builder`) and email address.
4. Set a strong passphrase (remember this value for `GPG_PASSWD`).

Retrieve your **Key ID / Fingerprint** and export your **Private Key**:

```bash
# 1. List secret keys and copy the 40-character fingerprint (GPG_KEY_IDS)
gpg --list-secret-keys --keyid-format=long

# 2. Export ASCII-armored private key (GPG_PRIVATE)
gpg --armor --export-secret-keys YOUR_KEY_FINGERPRINT
```

> **Security Warning:** Never commit your private key or passphrase into Git. Always store them in GitHub Encrypted Secrets.

### Step 5.2 — Add GitHub Secrets

Go to **GitHub Repository → Settings → Secrets and variables → Actions → Secrets → New repository secret**, and add:

| Secret Name | Value Description |
| :--- | :--- |
| `GPG_PRIVATE` | Full output of `gpg --armor --export-secret-keys <FINGERPRINT>` (including `-----BEGIN PGP PRIVATE KEY BLOCK-----` and `-----END PGP PRIVATE KEY BLOCK-----`). |
| `GPG_KEY_IDS` | Your 40-character GPG key fingerprint (or space/comma-separated fingerprints if using multiple keys; the first key is used as primary signer). |
| `GPG_PASSWD` | The passphrase protecting your GPG private key. |

### Step 5.3 — Add GitHub Variables

Go to **GitHub Repository → Settings → Secrets and variables → Actions → Variables → New repository variable**, and add:

| Variable Name | Example Value | Notes |
| :--- | :--- | :--- |
| `REPO_BASEURI` | `https://<username>.github.io/<repo>` or `https://repo.yourdomain.com` | **Do not** include a trailing slash (`/`). **Do not** use a `github.com/.../releases` URL here. |

### Step 5.4 — Enable GitHub Pages

1. Go to **GitHub Repository → Settings → Pages**.
2. Under **Build and deployment → Source**, select **GitHub Actions**.
3. *(Optional)* If using a custom domain, enter it under **Custom domain** and configure your DNS `CNAME` record pointing to `<username>.github.io`.

---

## 6. Adding a New Package (Step-by-Step)

Adding a new package requires zero changes to the Python code or workflows. Follow these steps:

### Step 1: Copy the Template Directory
```bash
cp -r sources/_template sources/my-package
```

### Step 2: Place Your Custom Files (Optional)
Put only the files you want to add or replace into the corresponding subdirectories:
- `sources/my-package/binaries/` → Custom or patched executable binaries
- `sources/my-package/services/` → Custom `.service` systemd unit files
- `sources/my-package/assets/` → Wallpapers, icons, themes, CSS, fonts, or media
- `sources/my-package/config/` → Default configuration files (e.g., `config.kdl`, `hyprland.conf`)

Remove any unused example files (`*.example`) inside `sources/my-package/`.

### Step 3: Create `sources/my-package/metadata.json`
Create `sources/my-package/metadata.json` (do not leave `.example` on the filename):

```json
{
  "name": "niri",
  "arch": ["x86_64"],
  "pkgdesc": "Repackaged Niri Wayland compositor with custom assets and default config",
  "package": "https://example.org/archlinux/niri-25.02-1-x86_64.pkg.tar.zst",
  "license": ["GPL-3.0-or-later"],
  "provides": ["niri"],
  "upstream": "niri",
  "conflicts": ["niri"],
  "replaces": ["niri"],
  "depends": [],
  "optdepends": [],
  "binary_renames": {},
  "binary_mappings": {},
  "service_renames": {},
  "service_mappings": {
    "services/niri.service": "usr/lib/systemd/user/niri.service"
  },
  "asset_mappings": {
    "assets/wallpaper.png": "usr/share/niri/wallpaper.png"
  },
  "config_mappings": {
    "config/config.kdl": "etc/xdg/niri/config.kdl"
  },
  "options": {
    "strip": false,
    "backup": ["etc/xdg/niri/config.kdl"],
    "retain_old_versions": 1
  }
}
```

### Step 4: Commit and Push
```bash
git add sources/my-package
git commit -m "feat(packages): add my-package"
git push origin main
```
GitHub Actions will automatically discover `sources/my-package/metadata.json`, build the package in a parallel batch, sign it, and publish it.

---

## 7. Complete `metadata.json` Schema Reference

### Required Fields

| Field | Type | Description |
| :--- | :--- | :--- |
| `name` | `string` | Final Pacman package name (lowercase alphanumeric, `@`, `.`, `_`, `+`, `-`). |
| `arch` | `list[string]` | Target architectures, e.g., `["x86_64"]` or `["any"]`. |
| `pkgdesc` | `string` | Human-readable package description shown in `pacman -Si`. |
| `package` | `string` | Direct `http://` or `https://` URL to the upstream `.pkg.tar.zst` archive (supports URL-encoded tags such as `%2F`). |
| `license` | `list[string]` | SPDX license identifiers, e.g., `["GPL-3.0-or-later"]` or `["MIT"]`. |

### Optional Dependency & Relation Fields

| Field | Type | Description |
| :--- | :--- | :--- |
| `upstream` | `string` | Upstream package name if different from `name`. |
| `provides` | `list[string]` | Virtual packages or names provided by this package. |
| `conflicts` | `list[string]` | Packages that conflict with this package. |
| `replaces` | `list[string]` | Obsolete packages replaced by this package during `pacman -Syu`. |
| `depends` | `list[string]` | Extra runtime dependencies merged with upstream `.PKGINFO` dependencies. |
| `optdepends` | `list[string]` | Optional dependencies (`"pkg: reason"`). |

### Optional Repacking Mapping Fields

All destination paths are relative to the package root filesystem (leading `/` is automatically normalized; `..` traversal is forbidden).

| Field | Key Format | Value Format | Behavior |
| :--- | :--- | :--- | :--- |
| `binary_renames` | Path inside upstream package (`usr/bin/Old`) | New path inside package (`usr/bin/new`) | Renames or moves an existing upstream executable. |
| `binary_mappings` | Path inside `sources/<pkg>/` (`binaries/tool`) | Target path in rootfs (`usr/bin/tool`) | Installs/overwrites executable with `chmod +x` preserved. |
| `service_renames` | Path inside upstream package | New path inside package | Renames or moves an upstream systemd unit file. |
| `service_mappings` | Path inside `sources/<pkg>/` (`services/app.service`) | Target path in rootfs (`usr/lib/systemd/user/app.service`) | Adds or replaces systemd system or user unit files. |
| `asset_mappings` | Path inside `sources/<pkg>/` (`assets/logo.svg`) | Target path in rootfs (`usr/share/pixmaps/app.svg`) | Installs/replaces icons, wallpapers, CSS, fonts, themes, or media. |
| `config_mappings` | Path inside `sources/<pkg>/` (`config/app.conf`) | Target path in rootfs (`etc/xdg/app/app.conf`) | Installs/replaces default configuration files. |

### Optional `options` Object

| Key | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `strip` | `boolean` | `false` | If `false`, adds `!strip` to `PKGBUILD` so prebuilt binaries are not stripped again. |
| `backup` | `list[string]` | `[]` | Files protected by Pacman (`.pacnew`) during package upgrades. Paths in `config_mappings` are automatically included. |
| `retain_old_versions` | `integer` | `1` | Number of previous package versions to keep in the repository before pruning. |
| `sha256` | `string` | `null` | Optional 64-character hex SHA-256 checksum to verify the downloaded upstream archive. |

### Execution Order During Repacking

1. Extract upstream `.pkg.tar.zst` into an isolated temporary rootfs (`bsdtar`).
2. Validate `.PKGINFO`, architecture compatibility, and check for path traversal / symlink escapes.
3. Strip upstream `.INSTALL` / `.CHANGELOG` scriptlets so untrusted upstream hooks never execute automatically.
4. Apply `binary_renames` → `binary_mappings` → `service_renames` → `service_mappings` → `asset_mappings` → `config_mappings`.
5. Run `sources/<pkg>/scripts/repack.py` (if present).
6. Validate final filesystem integrity and generate `sources/<pkg>/builder/PKGBUILD`.

---

## 8. Custom Repack Scripts (`scripts/repack.py`)

For advanced transformations that cannot be expressed via static file mappings (such as patching a text config file or creating custom symlinks), place an executable script at `sources/<package>/scripts/repack.py`.

Morgan runs this script in an isolated subprocess with the following environment variables:

| Environment Variable | Description |
| :--- | :--- |
| `PACKAGE_NAME` | Package `name` from `metadata.json`. |
| `PACKAGE_VERSION` | Upstream `pkgver` parsed from `.PKGINFO`. |
| `PACKAGE_SOURCE` | Path to the downloaded upstream `.pkg.tar.zst` file. |
| `PACKAGE_ROOT` | Path to the extracted staging root filesystem (`/` of the package). |
| `PACKAGE_SOURCE_DIR` | Path to `sources/<package>/`. |
| `PACKAGE_ARCH` | Target architecture (e.g., `x86_64`). |

**Example `sources/niri/scripts/repack.py`:**

```python
import os
from pathlib import Path

pkg_root = Path(os.environ["PACKAGE_ROOT"])
desktop_file = pkg_root / "usr/share/wayland-sessions/niri.desktop"

if desktop_file.is_file():
    text = desktop_file.read_text(encoding="utf-8")
    text = text.replace("Name=Niri", "Name=Niri (Morgan)")
    desktop_file.write_text(text, encoding="utf-8")
```

If `repack.py` exits with a non-zero status code, the build aborts immediately and does not publish a broken package.

---

## 9. Command-Line Interface (CLI) Usage

Run all CLI commands from the repository root directory:

```bash
# List all discovered packages in sources/
python3 -m packers.create --list

# Validate metadata and generate PKGBUILD for a single package without building
python3 -m packers.create --package niri --dry-run

# Build a single package into build/
python3 -m packers.create --package niri --build-only

# Force rebuild a single package even if cached
python3 -m packers.create --package niri --build-only --force

# Build all discovered packages
python3 -m packers.create --all --build-only

# Clean temporary files inside build/
python3 -m packers.create --clean
```

---

## 10. CI/CD Pipeline (GitHub Actions)

Morgan uses two decoupled workflows for speed and repository safety:

### 1. `builder.yml` — Parallel Batch Builder
- **Triggers:** Push to `main` (affecting `sources/**`, `packers/**`, or workflows) or manual `workflow_dispatch`.
- **Batch Parallelism:** Discovers all valid packages in `sources/` and groups them into batches of **2 packages** (`batch_size: 2`).
- **Execution:** Runs batches sequentially (`max-parallel: 1`), while building up to **2 packages in parallel** inside each batch using a non-root `builder` user in `archlinux:base-devel`.
- **Output:** Uploads `.pkg.tar.zst` files as workflow artifacts.

### 2. `repack.yml` — Serial Repository Signing & Publishing
- **Triggers:** Automatically upon successful completion of `Morgan Parallel Batch Builder` (`workflow_run`), or manually via `workflow_dispatch`.
- **Concurrency Control:** Uses a global concurrency lock (`Morgan-repository-publish`) so repository database updates are strictly serialized and immune to race conditions.
- **Steps:**
  1. Imports `GPG_PRIVATE` and exports `repository/public-key.asc`.
  2. Signs packages and updates `Morgan.db` / `Morgan.files` using `repo-add`.
  3. Uploads `.pkg.tar.zst` and `.pkg.tar.zst.sig` binaries to **GitHub Releases** (`packages-x86_64`).
  4. Deploys database files, signatures, and `public-key.asc` to **GitHub Pages** (`REPO_BASEURI`).

---

## 11. Client Setup (Installing Packages on Arch Linux)

Once your repository is published, any Arch Linux user can subscribe to it in three steps:

### Step 1: Import and Trust the Repository GPG Key
Replace `https://averoza.github.io/Morgan` with your actual `REPO_BASEURI`:

```bash
curl -fsSL https://averoza.github.io/Morgan/public-key.asc -o /tmp/Morgan-public-key.asc
sudo pacman-key --add /tmp/Morgan-public-key.asc
sudo pacman-key --lsign-key YOUR_GPG_KEY_FINGERPRINT
rm -f /tmp/Morgan-public-key.asc
```

### Step 2: Add the Repository to `/etc/pacman.conf`
Append the following section to `/etc/pacman.conf`:

```ini
[Morgan]
SigLevel = Required DatabaseOptional
Server = https://averoza.github.io/Morgan/$arch
```

### Step 3: Synchronize and Install Packages
```bash
sudo pacman -Syu
sudo pacman -S niri
```

---

## 12. Security & Supply Chain Best Practices

- **No Root `makepkg` Execution:** CI containers create an unprivileged `builder` user and execute `makepkg` via `runuser` to protect the build environment.
- **Path Traversal & Symlink Escape Defense:** Every extracted entry and mapping path is normalized and verified against the staging directory boundary before any file operation occurs.
- **Upstream Scriptlet Isolation:** Upstream `.INSTALL` and `.CHANGELOG` hooks are stripped during extraction and never executed automatically on the build runner.
- **Atomic File Writes & Locking:** Database updates and file copies use temporary files with `os.replace()` and file locks to prevent half-written repository metadata.
- **Pinned GitHub Actions:** Third-party actions are pinned to immutable commit SHAs, and GPG secrets are isolated exclusively to the publishing job.

---

## 13. Troubleshooting

### `ModuleNotFoundError: No module named 'packers'`
- **Cause:** Running `python3 packers/create.py` from a working directory where the repository root is not on `sys.path`.
- **Fix:** Always invoke the CLI as a module from the repository root:
  ```bash
  python3 -m packers.create --list
  ```

### `bsdtar: Error opening archive: Unrecognized archive format`
- **Cause:** The `package` URL in `metadata.json` returned an HTML page (e.g., HTTP `404` or `302` login page) or an empty/corrupted file instead of a valid `.pkg.tar.zst` archive.
- **Fix:** Test the URL directly with `curl -I -L "<URL>"` to verify it resolves to a binary file (`application/zstd` or `application/octet-stream`).

### `ERROR: Running makepkg as root is not allowed`
- **Cause:** Running `makepkg` directly as UID `0` inside a Docker container.
- **Fix:** Ensure `builder.yml` creates the non-root `builder` user and `packers/pkgbuild.py` invokes `runuser -u builder -- makepkg ...` when `os.geteuid() == 0`.

### `gpg: signing failed: No secret key` or `Inappropriate ioctl for device`
- **Cause:** `GPG_PRIVATE` or `GPG_KEY_IDS` is missing/malformed, or `gpg` attempted an interactive passphrase prompt.
- **Fix:** Verify `GPG_PRIVATE` contains the full ASCII-armored private key block and `GPG_PASSWD` matches the key's passphrase.

### `pacman -Syu` reports `invalid or corrupted database (PGP signature)`
- **Cause:** The client has not imported or locally signed `public-key.asc`, or `SigLevel` is misconfigured.
- **Fix:** Re-run `pacman-key --add` and `pacman-key --lsign-key <FINGERPRINT>` on the Arch Linux client machine.





### Catatan Penting Saat Menguji ke `pacman`

* **pastikan github page menggunakan action**

* **Pastikan `repack.yml` sudah pernah sukses dijalankan:** Database (`morga.db` / `venusta.files`) harus sudah ter-deploy ke `REPO_BASEURI` dan file `.pkg.tar.zst` (beserta `.sig` jika ditandatangani) sudah tersedia di lokasi yang direferensikan database.
* **Sinkronisasi URL paket vs lokasi di GitHub Releases:** Jika file `.pkg.tar.zst` disimpan di GitHub Releases (bukan di folder `$arch` yang sama dengan `morga.db` di GitHub Pages), pastikan entri/URL di database `repo-add` atau struktur path hosting Anda memang dapat dijangkau saat `pacman -S` berjalan—jika tidak, `pacman` akan gagal mengunduh file `.pkg.tar.zst`.