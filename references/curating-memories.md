# Curating Claude Code memories

Reference for the `memory-register` skill. **Read this before** auditing, cleaning
up, consolidating, or reorganizing memories — or whenever deciding whether
something belongs in a memory at all, what type it should be, or where it should
point. The register page is the verification surface; this is the judgment.

## The workbench loop

Curation is interactive, with the live page as the feedback loop:

1. Serve the page in the background (`build_register.py --serve`) and open it.
2. Propose one change to the memories (retype, rewrite, split, merge, delete,
   relocate, add links).
3. Apply it on disk — **one change at a time; confirm with the user before any delete.**
4. The page auto-reloads — verify it landed (count, type, store, ordering, hook).
5. Repeat.

Small, reversible steps. The page makes each change's effect visible immediately.

## How Claude memory works (mechanics)

- **Per-repo stores:** `~/.claude/projects/<encoded-cwd>/memory/*.md`, with a
  `MEMORY.md` index loaded at session start (~first 200 lines / 25 KB).
- **Keyed to the git repo root.** All worktrees/subdirs of one repo share one
  store; separate *clones* are separate brains (symlink their `memory/` dirs to
  share). Outside a git repo, the launch directory is the root.
- **Strictly project-scoped — no inheritance, no global memory tier.** Home `~`
  is just another project store. Only `~/.claude/CLAUDE.md` and `~/.claude/rules/`
  load in every session.
- **`/cd` relocates CLAUDE.md, skills, and settings — but NOT memory.** Memory
  binds at launch (until a fresh launch / `/resume`).
- Mental model: **one memory brain per git repo.**

**Docs vs. this setup.** The official feature (https://code.claude.com/docs/en/memory)
is `MEMORY.md` + on-demand topic files; toggle with `/memory`, settings
`autoMemoryEnabled` / `autoMemoryDirectory`, env `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`.
The structured frontmatter below (`metadata.type`, the `**Why:**` / `**How to apply:**`
convention) is **this environment's convention** on top of that base — richer than
the public docs. Treat the frontmatter as authoritative here; cite the docs for
the underlying mechanism. (Distinct from the API "memory tool" — not this.)

## Anatomy of a good memory

- **One fact per file** — granular recall; easy to prune or relocate.
- Frontmatter: `name` (kebab slug), `description` (the one-line recall hook — this
  is what gets matched, so make it specific), `metadata.type`.
- Body = the fact. For `feedback` / `project`, follow with `**Why:**` and
  `**How to apply:**`. Convert relative dates to absolute.
- Link related memories with `[[name]]`.
- Add a one-line pointer to `MEMORY.md` (`- [Title](file.md) — hook`).
- **`metadata.type` is the source of truth, not the filename prefix** — prefixes
  can lie (audit the frontmatter, not the name).

## The types — pick by intent

| Type | Holds | One-line test |
|---|---|---|
| `reference` | facts / how-things-work / procedures | acting against it makes me **wrong** |
| `feedback` | how I should behave (corrections, confirmed approaches); carries Why / How-to-apply | acting against it is **disrespectful of a preference** |
| `project` | in-flight work, goals, constraints (dated) | — |
| `user` | who the user is (role, prefs, context) | — |
| `note` / untyped | legacy or frontmatter-less | retype if it fits a real type |

`type: user` does **not** make a memory global — it still loads only from its store.

## Memory vs. a knowledge base (Obsidian / wikis)

If the user has a knowledge base — Obsidian (`.obsidian/`), Logseq (`.logseq/`), a
`notes`/`vault`/`wiki` dir, Notion, etc. — there is a boundary (the register's
console prints any KB it detects; use it as the cue):

- **Memory = operating instructions for Claude:** how to work, where things live,
  durable preferences, in-flight constraints. Short. Loads automatically.
- **Knowledge base = human-facing durable content:** concepts, people, companies,
  article clippings, project write-ups. Browsable, editable, the user's canonical source.

Rules of thumb:
- A "memory" that is really a **note / article / profile / how-to-think** → move the
  content to the KB; if Claude still needs to find it, leave a terse **pointer
  memory** (`reference`) that says *where to look*, not the content. (E.g. *"team &
  people facts live in the vault's `people/` folder — read there."*)
- **Don't duplicate KB content into memory** — it drifts. Point, don't copy.
- Conversely, a durable *operating instruction* trapped as a vault note may belong
  in memory (or a rule/skill) so the right session actually loads it.

## Memory vs. skill vs. rule

- **A procedure you want in every session, regardless of launch folder → a
  user-level skill** (`~/.claude/skills/`), not memory. Memory is repo-scoped; a
  skill loads everywhere, on demand. (Common case: a verification or build workflow
  stored in one repo's memory that you keep wanting from other repos → rebuild it as
  a skill.)
- **A standing instruction / preference for every session → `~/.claude/CLAUDE.md`
  or `~/.claude/rules/`.**
- **A repo-specific operational fact → that repo's memory.**
- **Self-maintenance rule:** when you extract a skill (or rule) from memories,
  absorb the content and **delete or trim the source memories** so there is a
  single source of truth — and bake "revisit related memories on each change" into
  the skill itself so it can't be forgotten.

## What does NOT belong in a memory

- Code structure, git history, past fixes — anything verifiable from the repo.
- Anything already in CLAUDE.md / rules (a global duplicate).
- Conversation-only detail that doesn't generalize.
- A symptom + fix that a skill already owns.
- Point-in-time claims stated as live truth — memories are observations; if one
  cites a file / flag / line, it can rot. Verify before relying.

**What does:** durable, non-obvious facts, preferences, or procedures the right
future session needs and can't re-derive.

## Cross-linking — what points to what

- Link related memories with `[[name]]`; build clusters (e.g. all the mail/calendar
  memories link each other).
- A pointer memory links to the KB note or skill it defers to; a memory that points
  at an artifact stays terse — the artifact is the point.
- Keep `MEMORY.md` in sync — one line per memory; reconcile when the file count and
  the index drift.
- When deleting, clean dangling `[[…]]` backlinks in survivors. **Preserve mtimes**
  on link-only edits so the register's date timeline doesn't shift.

## Cleanup / reorg playbook

1. **Scope it.** Decide which stores are in play (the register auto-discovers all;
   you may focus on a subset).
2. **Read the register.** Skim by store and type; the ribbon shows accumulation,
   the chips show type/store balance, search finds overlaps.
3. **Find the work** (smells below).
4. **One change at a time, verifying on the page:**
   - **Retype / rename** a mislabeled memory (fix `metadata.type`; rename the file to match).
   - **Split** an overloaded multi-fact file into atomic facts.
   - **Merge** only true duplicates of the *same* fact; keep distinct-but-related ones atomic + linked.
   - **Relocate** KB content → leave a pointer memory.
   - **Extract** a want-it-everywhere procedure → a skill; then delete the source memories.
   - **Delete** stale / wrong / duplicate — **confirm first**, clean backlinks, update `MEMORY.md`.
5. **Let the page reload**, re-read the affected cards, confirm counts and types.

Decision order for "does this belong, and where":

```
verifiable from repo / already in CLAUDE.md?        → delete (don't store)
human-facing durable content + user has a KB?       → move to KB, leave a pointer
a procedure you want in EVERY session?              → make a skill, delete the memory
a standing global preference?                       → CLAUDE.md / rules
otherwise keep as memory → is metadata.type right?
                                       one fact?  linked?  in MEMORY.md?
```

## Smells that trigger a cleanup

- Two stores assert the same fact.
- Filename prefix disagrees with `metadata.type`.
- A memory reads like an article / profile / how-to-think → KB material.
- A repo memory describes something you keep wanting in *other* repos → skill material.
- A memory restates a CLAUDE.md / rules instruction.
- `MEMORY.md` line count ≠ memory file count (index drift).
- A memory cites a file / flag / line that may no longer exist.

## Worked example — a real consolidation

The moves that recur in practice, as a model:

- **Inventory first, then consolidate.** A multi-repo cleanup typically drops the
  managed set by ~20% just by removing duplicates and stale entries.
- **Anchor on the model:** git-repo-scoped, no global tier, `/cd` doesn't pull
  memory; the type taxonomy; `metadata.type` is truth, not the prefix; the
  reference-vs-feedback test above.
- **Clones share via symlink** — point sibling checkouts' `memory/` dirs at one
  store so they stop drifting into separate brains.
- **Type hygiene:** a `project`-mislabeled "do this unprompted" directive was really
  `feedback` → retyped + renamed to match. Audit the frontmatter, not the name.
- **Don't-merge call:** keep related-but-distinct facts atomic + linked rather than
  fused (different types; each reused beyond one context; one-fact-per-file aids recall).
- **Extract skills from memory:** a workflow stored as repo-scoped memory that you
  keep wanting elsewhere → rebuild as a user-level skill, then fold + delete the
  source memories and bake in a self-maintenance rule.
- **Deletion passes** prune stale / duplicate memories — a symptom+fix a skill now
  owns, or anything CLAUDE.md / rules already cover.

## Going deeper

- **Official docs:** https://code.claude.com/docs/en/memory — plus the `/memory`
  command (toggle auto-memory, open the folder) and settings `autoMemoryEnabled` /
  `autoMemoryDirectory`. The public docs describe the base `MEMORY.md` + topic-files
  feature; the structured frontmatter here is this setup's convention.
- For current or edge detail, **dispatch the `claude-code-guide` agent** or WebFetch
  the docs on demand rather than guessing — the feature evolves.
