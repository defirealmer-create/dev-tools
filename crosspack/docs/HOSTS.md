# Hosts

Crosspack maps one skill onto the folders where Claude Code, Codex, Grok Build, and Cursor look for Agent Skills. Paths below are what `crosspack paths` and `crosspack map` emit from `src/crosspack/hosts.py`. The `<name>` segment is the skill’s frontmatter `name`.

## Discovery destinations

| Host | Scope | Path | Shared? |
|------|-------|------|---------|
| Claude Code | project | `.claude/skills/<name>/` | no |
| Claude Code | user | `~/.claude/skills/<name>/` | no |
| Codex | project | `.agents/skills/<name>/` | **yes** |
| Codex | user | `~/.agents/skills/<name>/` | **yes** |
| Grok Build | project | `.grok/skills/<name>/` | no |
| Grok Build | user | `~/.grok/skills/<name>/` | no |
| Cursor (default) | project | `.agents/skills/<name>/` | **yes** |
| Cursor | user | `~/.cursor/skills/<name>/` | no |
| Cursor | user | `~/.agents/skills/<name>/` | **yes** |
| Cursor (`--path cursor-native`) | project | `.cursor/skills/<name>/` | no |

User paths keep the `~/` form in `paths` output. `map` resolves them under `$HOME` (or the process home) and prints absolute destinations.

## Shared surface: `.agents/skills`

`.agents/skills` is the shared project/user layout for **Codex and Cursor**. Crosspack labels those rows `shared` in CLI output so you do not treat them as Codex-only:

```text
codex | project | .agents/skills/my-skill/ | shared
cursor | project | .agents/skills/my-skill/ | shared
```

Copying once into a project’s `.agents/skills/<name>/` is enough for both hosts that read that path. Claude and Grok use their own directories and are never labeled shared.

## Grok Build

Grok destinations in Crosspack are only:

- project: `.grok/skills/<name>/`
- user: `~/.grok/skills/<name>/`

Crosspack does not emit a Grok row under `.agents/skills/`.

## Cursor alternate: `--path cursor-native`

By default Cursor’s **project** destination is the shared `.agents/skills/<name>/` path. If you want Cursor’s native project tree instead:

```bash
crosspack paths ./my-skill --path cursor-native
crosspack map ./my-skill --host cursor --path cursor-native
```

That switches the project row to `.cursor/skills/<name>/` (not labeled shared). User destinations stay `~/.cursor/skills/<name>/` and `~/.agents/skills/<name>/`.

## Example: `paths` on a clean skill

```bash
crosspack paths tests/fixtures/good-skill
```

Default output includes Claude and Grok host-specific rows, Codex shared rows, and Cursor’s default shared project row plus both user paths. Add `--path cursor-native` to replace Cursor’s project line with `.cursor/skills/good-skill/`.

## Honesty notes

- These are install/discovery *folders*, not claims about each product’s UI or sync features.
- Crosspack does not call host CLIs; it only knows the path table above.
- Labels come from `Destination.shared` / `label` in `hosts.py`, printed by `format_paths_row`.

## Rival honesty (path wedge)

Nearby tool [`agent-skills-lint`](https://github.com/swarmclawai/agent-skills-lint) also installs across agents. Its Cursor flavor targets `.cursor/rules/<name>.mdc` (Cursor *rules*), which is not the Agent Skills layout. Crosspack refuses that mapping:

| Topic | Crosspack | agent-skills-lint (Cursor flavor) |
|-------|-----------|-----------------------------------|
| Cursor project | `.agents/skills/<name>/` (default) or `.cursor/skills/<name>/` (`--path cursor-native`) | `.cursor/rules/<name>.mdc` |
| Skill file | `SKILL.md` bundle | `.mdc` rule file |
| Grok | `.grok/skills/<name>/` (project + user) | no Grok flavor |

Steal later if useful: `--json` envelopes and collision checks (v1.1). Do not copy the Cursor→rules default.
