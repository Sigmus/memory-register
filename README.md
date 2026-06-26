# memory-register

A [Claude Code](https://claude.com/claude-code) skill that renders **a live,
auto-reloading register of every file-based memory on your machine** — and doubles
as a curation workbench for cleaning them up.

Claude Code keeps per-project "memories" as markdown files under
`~/.claude/projects/<project>/memory/`. Over time they pile up across repos and it's
hard to see what you have. This skill scans **every** store and renders a single,
self-contained HTML page: an accession-timeline ribbon, type/store stats, live
search, folder/type filter chips, light/dark themes, and one card per memory.

The visual design is frozen in `build_register.py`, so re-running only refreshes the
data — the look never drifts.

## Requirements

Python 3 — **standard library only**, no dependencies. Works on macOS and Linux.

## Use it

As a Claude Code skill, clone into your skills directory:

```bash
git clone https://github.com/Sigmus/memory-register ~/.claude/skills/memory-register
```

Then ask Claude to "open the memory register". Or run it directly:

```bash
# Live dev server: serves http://127.0.0.1:8765/ and auto-reloads the page
# whenever a memory file or the script itself changes.
python3 build_register.py --serve

# One-off static file (good for sharing):
python3 build_register.py            # writes ~/memory-register.html and opens it
```

### Options

| Flag | Effect |
|---|---|
| `--serve` | Live-reload dev server (watches the memory files and this script). |
| `--port N` | Server port (default `8765`; scans the next 10 if busy). |
| `--out FILE` | Static output path (default `~/memory-register.html`). |
| `--config-dir DIR` | Scan a different config dir (default `$CLAUDE_CONFIG_DIR`, else `~/.claude`). |
| `--no-open` | Don't launch a browser. |

It auto-discovers every `projects/*/memory` store, decodes Claude Code's
dash-encoded project directories back to real paths, parses each memory's
frontmatter and creation date, and notes any knowledge base it finds (Obsidian,
Logseq, a notes/vault/wiki directory).

## Curating memories

`references/curating-memories.md` is a guide for auditing and reorganizing memories:
how memory scopes, the type taxonomy, when something belongs in a memory vs. a
knowledge base vs. a skill, a cleanup playbook, and the smells that trigger one. The
register page is the feedback loop — serve it, make a change, watch it reload.

## How Claude Code memory works

See the official docs: <https://code.claude.com/docs/en/memory>. Note that the
structured frontmatter (`metadata.type`, etc.) this skill reads is a convention some
setups layer on top of the base `MEMORY.md` feature; the skill degrades gracefully
for plain, frontmatter-less memory files.

## License

MIT — see [LICENSE](LICENSE).
