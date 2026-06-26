---
name: memory-register
description: Use when viewing, auditing, cleaning up, consolidating, reorganizing, or reasoning about Claude Code's file-based memories — including whether something belongs in a memory vs a knowledge base vs a skill, fixing memory types, pruning stale or duplicate memories, or curating them interactively. Renders a live, auto-reloading register of every memory store on the machine. Triggers - "open/refresh the memory register", "memory inventory", "audit/clean up/consolidate my memories", "is this memory in the right place", "what type should this memory be".
---

# The memory register

Two things in one skill:

1. **A live register** — a self-contained, auto-reloading HTML page of every
   file-based memory on this machine, read live from
   `<claude-config>/projects/*/memory/*.md`.
2. **A curation workbench** — a guide and feedback loop for auditing, cleaning up,
   consolidating, and reorganizing those memories, using the page to verify each change.

The register's **design is frozen** inside `build_register.py` (CSS, ribbon, stats,
filter/search/theme JS — all baked in). Re-running only refreshes the data, so the
look never drifts.

## Curating, auditing, or reorganizing memories

**Before any audit / cleanup / consolidation / placement or type decision, READ
[references/curating-memories.md](references/curating-memories.md).** It is the
judgment layer: how memory scopes (per-repo, no global tier), the type taxonomy and
how to pick, **memory vs. knowledge base vs. skill/rule**, what does and doesn't
belong, cross-linking, a cleanup/reorg playbook with a decision flowchart, the
smells that trigger a cleanup, and a worked example. Don't summarize it from here —
read it, then act.

**The loop:** serve the page in the background, then iterate — propose one memory
change, apply it (confirm before any delete), watch the page auto-reload, verify,
repeat. The register's console prints any **knowledge base** it detects (Obsidian,
Logseq, a notes/vault/wiki dir) — a cue that durable notes may belong there, not in
memory. For current Claude-memory docs, see https://code.claude.com/docs/en/memory
(and the `/memory` command); dispatch the `claude-code-guide` agent for edge detail.

## How it works

`build_register.py` (stdlib only — no pip installs):

1. Resolves the Claude config dir (`$CLAUDE_CONFIG_DIR`, else `~/.claude`) and the
   home dir **at runtime**, so the script is portable — it works unchanged on
   anyone else's machine. Safe to hand to a colleague.
2. Auto-discovers **every** `projects/*/memory` store, decoding Claude Code's
   dash-encoded project dirs back to real paths (resolved against the filesystem,
   so directories with literal dashes and sibling worktrees survive intact).
3. Parses each memory: `name` / `description` / `type` from frontmatter (falling
   back to filename + first line + `note` for legacy frontmatter-less files), the
   body, and the **creation date** (file birthtime, or mtime where the OS lacks it).
4. Emits the frozen template: dark/light themed, an animated accession ribbon
   (one colored tick per memory, positioned by date), type + per-store counts,
   live search, folder/type filter chips, and oldest-first memory cards.

## Steps

**Default — live dev server (preferred).** Don't regenerate a static file on every
change. Launch the watch server **in the background** and report its URL:
```
python3 ~/.claude/skills/memory-register/build_register.py --serve
```
It serves `http://127.0.0.1:8765/`, opens the browser once, and **auto-reloads the
page** whenever anything changes:
- a memory file is added / removed / edited → in-process rebuild, page reloads;
- `build_register.py` itself is edited (tuning CSS / template) → the server
  re-execs with the fresh code on the same port, and the page reloads.

Run it with `run_in_background` so it keeps serving across turns; the user keeps
the tab open while you iterate. Report the URL and the per-store summary it prints.

**Static one-off** (hand a colleague a single self-contained file):
```
python3 ~/.claude/skills/memory-register/build_register.py
```
Writes `~/memory-register.html` (no live-reload script), prints the summary, opens it.
Use `--out FILE` to choose the path.

Options:
- `--serve`           run the live-reload dev server (watches data + this script).
- `--port N`          server port (default 8765; scans the next 10 if busy).
- `--out FILE`        static output path (default `~/memory-register.html`).
- `--config-dir DIR`  scan a different `.claude` dir (default `$CLAUDE_CONFIG_DIR` or `~/.claude`).
- `--no-open`         don't launch a browser.

## Notes

- **Sharing the script.** `build_register.py` is fully self-contained and
  stdlib-only — copy that one file to another machine and run it; it finds that
  machine's home and `.claude` automatically. Default output lands at
  `~/memory-register.html` there.
- **Editing the design.** Change the `CSS` / `MAIN_JS` constants in
  `build_register.py`. Everything else is data; the template is the only thing
  that controls look and feel.
- **Worktrees duplicate memories.** Separate checkouts of the same repo each
  carry their own memory copy, so the same memory can appear once per store.
  Filter by folder to collapse.
