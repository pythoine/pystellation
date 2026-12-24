<p align="center">
  <a href="https://github.com/pythoine/pystellation">
    <img
      src="pystellation/assets/pystellation_logo.png"
      alt="Pystellation"
      width="256"
    >
  </a>
</p>

# Pystellation

**Python Source Visualiser**

Pystellation is a read-only 3D source-network visualiser for Python projects, built with Python and PySide6. It statically analyses Python source with `ast` and presents files, symbols and relationships as interactive networks without importing or executing the target project.

Current release: **0.3.5**

Repository: <https://github.com/pythoine/pystellation>

## What Pystellation is

Pystellation is designed for visually exploring Python source rather than editing or executing it. Open a project folder or supported ZIP archive and Pystellation builds a static model of files, classes, functions, methods, imports, calls, containment and inheritance.

The analysed project remains source data only. Pystellation does not import target modules, run project code, debug it, profile it, refactor it or modify its files.

<p align="center"><a href="https://raw.githubusercontent.com/pythoine/pythoine.github.io/main/screenshots/pystellation/visualiser.png"><img src="https://raw.githubusercontent.com/pythoine/pythoine.github.io/main/screenshots/pystellation/visualiser.png" alt="Pystellation" width="600"/></a></p>

## Highlights

- Read-only **Python source visualisation** using the standard-library `ast` parser.
- Interactive **3D source networks** with deterministic layout.
- Four focused views: **Files, Connections, Focus, and Flow**.
- Project tree linked to the same analysed nodes shown in the network.
- Conservative entry-point detection from source and project metadata.
- Folder and ZIP project loading with archive-safety checks.
- Search and direct node focusing.
- Incoming / Outgoing / Both traversal and depth controls in Focus and Flow.
- Relationship filtering for Calls, Imports, Contains and Inherits.
- Bubble flagging for visually retaining important nodes.
- Mouse, precision-touchpad and touchscreen interaction.
- Optional node details, disabled by default.
- Pystellation Night interface with consistent 32 px primary controls.
- Searchable live **Keyboard Shortcuts** dialog derived from the application's current QActions.

## Interface

Pystellation keeps its interface deliberately compact.

### Top controls

- **Pystellation** — opens the application menu.
- **Open** — choose a Python project folder.
- **Rescan** — reanalyse the currently loaded folder or original ZIP.
- **Search** — locate a file, class, function or method.
- **Fit** — fit the current network in view.
- **Reset** — reset the 3D view.

### Viewing modes

The network-side row beneath the main top bar contains:

- **Files** — file and external-module import structure.
- **Connections** — files, classes, functions and methods with source relationships.
- **Focus** — depth-limited neighbourhood around the selected node.
- **Flow** — reachable relationships from the strongest entry point or selected anchor.

`Ctrl+1` through `Ctrl+4` select these four modes in the same order.

### Network controls

The stable row below the 3D network contains:

- **Direction** — Incoming / Outgoing / Both.
- **Depth** — 1 / 2 / 3 / All.
- **Calls**
- **Imports**
- **Contains**
- **Inherits**

Controls remain in one location while irrelevant controls are disabled for the selected view. Files uses Imports; Connections uses Calls, Contains and Inherits; Focus and Flow use all relationship controls plus Direction and Depth.

### Project sidebar

The Project sidebar starts immediately below the main top bar and occupies the remaining application height. It can be shown or hidden and placed on either the left or right.

The tree represents project → files → classes/functions/methods. Selecting a tree item selects and focuses the corresponding network node.

### Pystellation menu

- **Details on selection**
- **Project sidebar**
- **Project sidebar side**
  - Left
  - Right
- **Help** — `F1`
- **Keyboard Shortcuts**
- **GitHub Repository**
- **Raise an Issue**
- **About Pystellation**
- **Quit**

The About dialog follows the shared Nuxpad-style application convention: centred application artwork, application name, release version, product descriptor, short description, repository/build/licence details and an OK button.

**Keyboard Shortcuts** opens a modeless searchable shortcut inventory built from Pystellation's live QAction assignments. It supports category filtering, fuzzy shortcut-token matching, alternating rows and a two-column Command / Shortcut table.

## Exploration modes

### Files

Shows Python files and external modules as a dependency network. Edges represent imports.

### Connections

Shows files, classes, functions and methods. Edges represent containment, calls and inheritance.

### Focus

Shows a depth-limited neighbourhood around the selected or focused node using the chosen Direction, Depth and relationship filters.

### Flow

Shows reachability beginning at the strongest detected entry point, or from a node deliberately selected through the tree, search or network.

Entry-point detection is conservative. Pystellation considers `pyproject.toml` console scripts, `__main__.py`, `if __name__ == "__main__":`, and conventional launcher filenames such as `main.py`, `app.py` and `run.py`. Ties remain explicit rather than being silently guessed away.

## Project and ZIP handling

Pystellation accepts a Python project folder or ZIP archive.

ZIP entries are checked before extraction for unsafe traversal, absolute or drive paths, symlinks and special files. Existing archive-size and safety limits are applied before staging. The target project is never executed as part of analysis.

Rescan retains the original folder or ZIP as the source rather than treating a temporary extraction directory as the project identity.

## Interaction

- **Mouse drag on empty network** — orbit.
- **Mouse wheel** — zoom.
- **Middle/right mouse drag** — pan.
- **Touchpad two-finger scroll** — pan.
- **Touchpad pinch/native zoom** — zoom around the gesture position.
- **Touchpad click-drag on empty network** — orbit.
- **Touch one-finger drag on empty network** — orbit.
- **Touch pinch** — zoom around the fingers.
- **Touch two-finger drag** — pan, including simultaneous pan and zoom.
- **Click/tap node** — select.
- **Double-click/double-tap node** — focus.
- **Two-finger double-tap** — fit network.
- **Long-press node** — flag or unflag.
- **F** — flag or unflag the selected bubble while the network has focus.
- **Esc** — back from focus or reset the 3D view while the network has focus.
- **Search + Enter** — locate and focus a matching node.

There is no inertial spinning.

## Appearance

Pystellation uses the fixed **Pystellation Night** visual language: deep midnight/navy surfaces, restrained antique-gold accents, relationship-aware network colours and dimensional network bubbles.

Primary top-bar, mode and network controls use a consistent **32 px** visible height. Hover, pressed and checked states change appearance without changing control geometry.

The Project tree uses flat full-row selection and larger touch targets when touchscreen input is detected.

## Useful keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+O` | Open |
| `Ctrl+1` | Files |
| `Ctrl+2` | Connections |
| `Ctrl+3` | Focus |
| `Ctrl+4` | Flow |
| `F` | Flag / Unflag Selected Bubble |
| `Esc` | Back / Reset View |
| `F1` | Help |
| `Ctrl+Q` | Quit |

**Pystellation → Keyboard Shortcuts** provides the live shortcut inventory in a searchable, category-filtered dialog.

## Running from source

Pystellation requires **Python 3.11+** and **PySide6 6.7+** on the host.

From the repository root:

```bash
./pystellation/pystellation.sh
```

or directly:

```bash
python3 main.py
```

Install the declared runtime dependency if needed:

```bash
python3 -m pip install -r pystellation/requirements.txt
```

The canonical source-portable entry point is root `main.py`.

## Architecture

```text
Python folder / ZIP
    ↓
safe source preparation
    ↓
AST analyser
    ↓
SourceNetwork
    ↓
Files / Connections / Focus / Flow
    ↓
deterministic 3D force layout
    ↓
interactive perspective scene
```

The analyser and network model are GUI-independent. The renderer receives analysed nodes, relationships and 3D positions rather than executing target source.

## Scope

Pystellation is a **Python Source Visualiser**. It does not currently provide source editing, debugging, profiling, runtime tracing, refactoring, AI assistance, IDE project management or a general development workbench.

That limited scope is intentional: Pystellation is meant to remain a focused visual tool for understanding Python source structure and relationships.

## License

Pystellation is licensed under the **GNU General Public License v3.0 or later**.

See `LICENSE` for the complete licence text.

## Links

- Pystellation: <https://github.com/pythoine/pystellation>
- Issues: <https://github.com/pythoine/pystellation/issues>
- Suite Pythoine: <https://github.com/pythoine/suite>
- Publisher: <https://github.com/brunonlinespace/brunonlinespace>

Copyright © 2026 Bruno Machado.
