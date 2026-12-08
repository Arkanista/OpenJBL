# OpenJBL — Agent Instructions

## Versioning Policy (SemVer `MAJOR.MINOR.PATCH`)

- **Single source of truth:** [`openjbl/version.py`](openjbl/version.py) (`VERSION_INFO`, `__version__`), always kept in sync with [`PKGBUILD`](PKGBUILD) (`pkgver`), [`packaging/flatpak/io.github.Arkanista.OpenJBL.metainfo.xml`](packaging/flatpak/io.github.Arkanista.OpenJBL.metainfo.xml), and [`packaging/plasmoid/io.github.Arkanista.OpenJBL/metadata.json`](packaging/plasmoid/io.github.Arkanista.OpenJBL/metadata.json).
- **When to bump:**
  - `patch` (`X.Y.Z -> X.Y.(Z+1)`): bug fixes, refactors, UI/translation polish, packaging fixes.
  - `minor` (`X.Y.Z -> X.(Y+1).0`): new user-facing features, new device/protocol capabilities, new CLI flags.
  - `major` (`X.Y.Z -> (X+1).0.0`): breaking CLI/config/protocol changes or first stable milestone.
- **How to bump (NEVER manually edit only one file):**
  1. Commit your code/documentation changes first.
  2. Preview the version bump:
     ```bash
     python3 scripts/bump_version.py <patch|minor|major|X.Y.Z> --dry-run
     ```
  3. Apply the bump, commit only the version files (`openjbl/version.py`, `PKGBUILD` with `pkgrel=1`, Flatpak `metainfo.xml`, and Plasmoid `metadata.json`), and create an annotated `vX.Y.Z` tag:
     ```bash
     python3 scripts/bump_version.py <patch|minor|major|X.Y.Z> --commit-tag
     ```
- **Verification checklist:**
  - Run `python3 -m unittest discover -s tests -v` (enforces `PKGBUILD` ↔ `openjbl.__version__` sync and strict EN/PL translation parity).
  - Run `python3 openjbl.py --version` and `python3 -m openjbl.probe --version` (on a clean tagged commit `vX.Y.Z`, both must print `OpenJBL vX.Y.Z` / `OpenJBL Probe vX.Y.Z` without `+g<sha>`).
  - When publishing a release to GitHub (`https://github.com/Arkanista/OpenJBL`), push both branch and tags:
    ```bash
    git push origin main --tags
    ```

## Core Project Guardrails

- Maintain strict EN/PL key parity in `openjbl/i18n.py`.
- Never send NV-write, FOTA, factory-reset RACE commands, or undocumented writes on HID Report `0x15`.
- Never query `0x0CD6` on local USB dongles (`"DONGLE"` in `chip_name`) while earbuds are docked/asleep inside the closed case.
