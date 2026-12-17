# IPA Studio RPA Skills

[中文](README.md) · [Download v3.4.1](https://github.com/xiuerhuahuazi/rpa-ipa-analyzer/releases/tag/v3.4.1) · [Changelog](CHANGELOG.md)

Trace an IPA Studio workflow from its entry point, decide which rules to reuse and package the same reviewed implementation for Codex and MobileWork.

| Task | Start here | Output |
| --- | --- | --- |
| Analyze, update or audit a project | [rpa-ipa-analyzer](skills/rpa-ipa-analyzer/SKILL.md) | Local snapshot, node files and reports |
| Review dependencies and migration scope | [ipa-to-skills](skills/ipa-to-skills/SKILL.md) | Capability plan and retest scope |
| Build for two hosts | [Delivery guide](delivery/README.md) | Two ZIPs and build.json with SHA-256 hashes |

## Try the synthetic example

Run from the repository root with Python 3.8+ and its standard library. Choose a new output directory for each build. To check an existing build, run only the second command.

```sh
python -X utf8 delivery/build.py delivery/example .ipa-local/demo
python -X utf8 delivery/build.py delivery/example .ipa-local/demo --verify
```

Expect `"verified": true`. Extract codex.zip and mobilework.zip separately. From each offline-record-review directory run the following command.

```sh
python -X utf8 scripts/cli.py reconcile assets/compare.json
```

R1 matches, R2 differs and R3 needs review. The example also supports progress summaries and reminder previews. It builds independently, so `plan_checked=false`. Test host discovery and business outcomes separately.

## Migrate a project

1. Extract from a local copy using the analyzer launcher below. Keep the entire .extracted_nodes directory. Verification needs both the manifest and node files.
2. From the repository root, substitute your paths and entry flow. Create a private working directory outside the repository first.
3. Review inputs, outputs, authentication, effects and tests using the [plan contract](skills/ipa-to-skills/references/contract.md). Set `review_status` to `reviewed` after review, then run the last command.

```sh
python -X utf8 skills/ipa-to-skills/scripts/plan.py ../work/.extracted_nodes/manifest.json --entry main.json --dependencies
python -X utf8 skills/ipa-to-skills/scripts/plan.py ../work/.extracted_nodes/manifest.json --entry main.json --draft ../work/plan.private.json
# Complete and review the draft before validation
python -X utf8 skills/ipa-to-skills/scripts/plan.py ../work/.extracted_nodes/manifest.json --entry main.json --plan ../work/plan.private.json --dependencies
```

4. Implement and test the portable logic. Select `capability_ids` in skill.json and pass both `--manifest` and `--plan` to [build and verify](delivery/README.md). For individual skills use the [file list and packaging guide](skills/ipa-to-skills/references/packaging.md).
5. Compare two complete snapshots against the old plan. Add `--external-change` for changes to external rules or templates. See [data flow and impact analysis](skills/ipa-to-skills/references/dataflow.md).

```sh
python -X utf8 skills/ipa-to-skills/scripts/impact.py ../old/manifest.json ../new/manifest.json --plan ../work/plan.private.json
```

Static reachability indicates a possible path. Review proposed groupings and unresolved dependencies manually. Keep projects, extracts, plans, logs and credentials private. Keep required SSO, login and token flows in the target skill. Set `validation_mode` independently to plan offline, staging or production checks. If the environment is unavailable, ship the skill with a record of untested steps and run them once the environment and authorization are available. Static checks and builds never initiate business calls.

## Modes

| Mode | Triggers | Output |
|------|----------|--------|
| **analyze** | "analyze this RPA project", `--depth quick\|standard\|deep` | `分析报告_*.md` |
| **update** | "update analysis report", incremental update | Surgical report patches |
| **audit** | "audit", security review | `AUDIT_REPORT.md` |

Do **not** install separate `rpa-ipa-update` / `rpa-ipa-audit` skills (removed in 3.2).

## Highlights

- **skills/ layout** aligned with popular agent-skill repos (`npx skills add`)
- **Platforms**: Claude Code / Cursor / Codex / OpenClaw / DSH
- **Token-optimized**: extract → skeleton → LLM; §2.2 references `.extracted_nodes/` (no full source paste)
- **CLI**: `extract/list/stats/trace/compare/diff/skeleton/patch/apply`
- **`apply` (3.3)**: write edited `N*.py|js` back into flow JSON with header strip, hash skip, and `bak_apply_*` backups
- **Evals**: golden manifest diff + promotion checks

## Install

Copy either skill directory into your host’s skill root. A complete snapshot lets you use ipa-to-skills independently. Keep delivery and skills together for the repository build tool.

```bash
git clone https://github.com/xiuerhuahuazi/rpa-ipa-analyzer.git
cd rpa-ipa-analyzer
mkdir -p ~/.claude/skills/rpa-ipa-analyzer
cp -r skills/rpa-ipa-analyzer/* ~/.claude/skills/rpa-ipa-analyzer/
# or ~/.cursor/skills/rpa-ipa-analyzer/
```

DSH: copy the same directory into a DSH skill root — user-wide `~/.agents/skills/rpa-ipa-analyzer/`,
or a single workspace's `<workspace>/.agents/skills/rpa-ipa-analyzer/` (lower rank, wins over the
user-wide copy). DSH picks it up without a restart. See `skills/rpa-ipa-analyzer/DSH.md`.

Remove any old `rpa-ipa-update` / `rpa-ipa-audit` skill folders after upgrading.

## Running the scripts

Always invoke through the bundled launcher rather than `python3 scripts/...`:

```bash
SK=~/.claude/skills/rpa-ipa-analyzer
sh "$SK/scripts/rpa.sh" extract  .      # scripts\rpa.cmd on Windows
sh "$SK/scripts/rpa.sh" skeleton . --depth standard
```

The launcher resolves a Python 3.8+ interpreter (validating each candidate) and always appends
`-X utf8`. Both matter: on Windows `python` / `python3` are often Microsoft Store App Execution
Alias stubs that exit `9009`, and without `-X utf8` CPython encodes stdout with the ANSI code page
(GBK on zh-CN) while the agent decodes as UTF-8 — Chinese node names reach the model as mojibake
with exit code **0**, silently corrupting every report.

## Synthetic regression tests

Run `python -m unittest discover -s tests -v` from the repository root.

## License

MIT
