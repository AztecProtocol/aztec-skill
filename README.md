# Aztec v6 Skill

The Aztec v6 Skill is an agent skill that helps an AI coding agent design, build, review and debug privacy-preserving apps on [Aztec](https://aztec.network) v6. It is for developers who build apps, wallets, fee-payment contracts (FPCs) or libraries on Aztec and work with an agent such as Claude Code or Codex. It holds what the reference docs do not: which design to choose and why, what each choice reveals and to whom, which designs fail, and how to check the result.

## What it covers

- Aztec.nr contracts: private and public state, notes and nullifiers, state-variable choice, messages and logs, authwits, calling other contracts.
- Accounts, keys and wallets; fee payment and FPCs; L1 portals and bridges; bringing a Noir circuit into an Aztec app.
- The app around the contracts: aztec.js, the PXE, front ends, backends, testing with TXE and a local network, deploying and upgrading.
- Design questions to ask the developer, decision graphs, privacy trade-offs, build practices, known bad designs, and paths to review your own work.

It does not cover other Aztec major versions, standalone Noir work, general zero-knowledge theory, other chains, or running sequencer and prover infrastructure.

## Target version

Aztec v6: every v6.x release (v6.0.0, v6.1.0 and later v6 releases). A feature added after v6.0.0 is labelled with the release or branch it is in. A feature that is only on Aztec's main branch is not part of v6 yet.

## Install

The repository is https://github.com/AztecProtocol/aztec-skill, written `AztecProtocol/aztec-skill` in the commands below. The plugin is called `aztec-v6`, and the marketplace in this repository is called `aztec-v6-skill`.

The ZIP for claude.ai carries a short skill description because claude.ai caps descriptions at 200 characters. [Claude Help Center](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills)

| Tool | Install | Test status |
|---|---|---|
| Claude Code | Run `/plugin marketplace add AztecProtocol/aztec-skill`, then `/plugin install aztec-v6@aztec-v6-skill`. The shell equivalents are `claude plugin marketplace add AztecProtocol/aztec-skill` and `claude plugin install aztec-v6@aztec-v6-skill`. Turn on auto-update for this marketplace under `/plugin` → Marketplaces. | Shell install tested locally. GitHub and the interactive commands are untested. |
| claude.ai | Download `aztec-v6-skill-<version>.zip` from [GitHub Releases](https://github.com/AztecProtocol/aztec-skill/releases/latest). Upload it under Customize → Skills, then turn it on there. | Upload untested. |
| Claude API | Upload the release ZIP to create a custom skill through the Skills API. See the [Claude API guide](https://platform.claude.com/docs/en/build-with-claude/skills-guide). | Upload untested. |
| Codex | Run `codex plugin marketplace add AztecProtocol/aztec-skill`, then open `/plugins` in Codex and install `aztec-v6` from `aztec-v6-skill`. | Marketplace and shell install tested locally. GitHub and `/plugins` are untested. |
| Gemini CLI extension | `gemini extensions install https://github.com/AztecProtocol/aztec-skill --ref=main`. The extension includes both the builder and maintainer skills. | Local extension install tested. GitHub install untested. |
| Gemini CLI single skill | `gemini skills install https://github.com/AztecProtocol/aztec-skill --path skills/aztec-v6` | Local folder install tested. GitHub install untested. |
| Antigravity | `agy plugin install https://github.com/AztecProtocol/aztec-skill`. The plugin includes both the builder and maintainer skills. | Untested. |
| Third-party `npx skills` | `npx skills add AztecProtocol/aztec-skill --skill aztec-v6`. The installer README calls this option “Choose one skill and agent.” See the [installer README](https://github.com/vercel-labs/skills#install-a-skill). | Untested. |
| GitHub CLI | `gh skill install AztecProtocol/aztec-skill aztec-v6 --agent <agent> --scope user`. Run `gh skill install --help` to list the supported agents. | Tested with `--from-local`. GitHub install untested. |
| GitHub Copilot CLI | Run `copilot plugin marketplace add AztecProtocol/aztec-skill`, then `copilot plugin install aztec-v6@aztec-v6-skill`. | Untested. |
| Manual copy | Copy `skills/aztec-v6/` into your agent's skills folder. It follows the [Agent Skills format](https://agentskills.io/specification). | Tested locally with Gemini CLI. |
| A clone of this repository | Use the existing skill links under `.claude/skills/` or `.agents/skills/`. | Links checked locally. |

If you have no GitHub SSH key, set `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1` before installing in Claude Code. Claude Code's one-step form is `claude plugin install aztec-v6 --marketplace AztecProtocol/aztec-skill` (untested).

Keep `--ref=main` on the Gemini extension install. It tracks the Git branch and avoids selecting the Claude upload ZIP as a Gemini release asset.

## Update

| Tool | Update | Test status |
|---|---|---|
| Claude Code | Run `claude plugin marketplace update aztec-v6-skill`, then `claude plugin update aztec-v6@aztec-v6-skill`. To enable background updates, open `/plugin` → Marketplaces → `aztec-v6-skill` and turn on auto-update. It is off by default for third-party marketplaces. | GitHub update and auto-update untested. |
| claude.ai | Download and upload the latest release ZIP. Enable the new upload and remove the previous copy. | Untested. |
| Claude API | Upload the latest release ZIP as a new version of your skill. See [Create Skill Version](https://platform.claude.com/docs/en/api/skills/versions/create). | Untested. |
| Codex | Run `codex plugin marketplace upgrade aztec-v6-skill`, then start a new Codex session. | GitHub update untested. |
| Gemini CLI extension | `gemini extensions update aztec-v6`. The install above follows `main`. Extensions installed from GitHub Releases follow the latest release tag unless pinned. | GitHub update untested. |
| Gemini CLI single skill | Run `gemini skills uninstall aztec-v6`, then repeat the single-skill install. | GitHub reinstall untested. |
| Antigravity | Run `agy plugin uninstall aztec-v6`, then repeat the install. | Untested. |
| Third-party `npx skills` | `npx skills update aztec-v6` | Untested. |
| GitHub CLI | `gh skill update aztec-v6` | GitHub update untested. |
| GitHub Copilot CLI | `copilot plugin update aztec-v6` | Untested. |
| Manual copy | Replace your copy of `skills/aztec-v6/` with the latest folder. | Untested. |
| A clone of this repository | `git pull` | GitHub update untested. |

After updating, start a new session (or clear the context). No tool replaces skill text that is already loaded in an open conversation, so the old version stays in use there.

## Use

Ask your agent to design, build, review or debug something on Aztec v6. The skill loads when the request matches its description, for example a request that names Aztec.nr, notes, authwits, the PXE, aztec.js, an FPC or an Aztec error message. You can also call it by name: in Claude Code, a plugin skill is `/aztec-v6:aztec-v6`.

The skill starts at `skills/aztec-v6/SKILL.md`, which tells the agent how to find what it needs in the body (`references/full-skill.md`, over 3 MB) without reading it whole. Expect the agent to ask you questions about your app before it designs anything, because the answers set the contract's shape.

## Disclaimer

The skill and everything else in this repository are provided for informational purposes only. Nothing here is the author, or any contributor, giving advice to anyone.

The skill's `[Author]` tags, and any wording in it that sounds like advice (Rules, Practices, Opinions, Defaults, recommendations, "guidance"), are not advice and are not the author giving advice. They are an effective way of writing a skill that helps an agent build working proofs of concept. Nothing in the skill is advice to deploy anything to mainnet or production.

The skill is not financial advice. It is not investment advice. It is not legal advice. It is not tax advice. It is not compliance or regulatory advice. It is not security advice. It is not an audit.

You are solely responsible for your use of the skill and for anything you or your agent build with it. The skill, and any agent using it, can be wrong or out of date. It is wise to check it against the pinned sources it cites, review and test your code, get an independent audit when the stakes warrant one, and check that your app meets the laws that apply to you and your users. These are suggestions, not conditions of the licence.

Aztec mainnet is in alpha. If your app will hold real value, see [`alpha-network-risks.md`](skills/aztec-v6/references/alpha-network-risks.md).

The skill is provided "as is", without warranties or conditions of any kind, under the Apache License 2.0: see sections 7 (Disclaimer of Warranty) and 8 (Limitation of Liability) of [LICENSE](LICENSE). To the extent the law allows, the Aztec Foundation, the author and contributors accept no liability for any use of the skill or anything built with it.

This section is not part of the licence and does not add to, limit or change it. Your rights to use, copy, change and share the skill are those the Apache License 2.0 in [LICENSE](LICENSE) gives you, and third-party material keeps its own licence (see [NOTICE](NOTICE)). If anything here seems to conflict with LICENSE, LICENSE governs.

## Report a problem

- Wrong, missing or outdated guidance in the skill: open an issue in this repository with the section (§ number), the Aztec component and version, a source link pinned to a tag or commit, and what you think the fix is. [CONTRIBUTING.md](CONTRIBUTING.md) says how to send a fix.
- A suspected security bug in Aztec code or in a contract: never report it in a public issue. Report it privately, as §24.2 of the skill describes (the Aztec Network bug bounty, GitHub private vulnerability reporting on the affected repository, or `security@aztec.foundation`).
- A bug in Aztec itself with no security impact: report it to the repository that holds the component, as §24.2 of the skill describes.

## Repository layout

- `skills/aztec-v6/`: the skill (`SKILL.md`, `references/`, `scripts/`).
- `skills/aztec-v6-maintainer/`: the rules for changing the skill, for contributors and their agents.
- `.claude-plugin/` holds the marketplace and Claude Code plugin manifests. Codex and Copilot CLI also read the marketplace.
- `gemini-extension.json` and `.antigravity-plugin/plugin.json` define the Gemini CLI extension and Antigravity plugin.
- `.github/workflows/release.yml` publishes the versioned skill ZIP with each GitHub Release.
- `tools/check-all.sh` and `tools/skill-checks/`: the checks every change must pass (run in CI by `.github/workflows/checks.yml`).
- `tools/bibliography/` and `tools/renumber/`: tools for adding pinned bibliography entries and checking them, and for renumbering sections.
- `checks/`: small Aztec v6 projects and measurement scripts behind claims in the skill, kept to re-check those claims on a new Aztec release. They need the Aztec toolchain; `checks/README.md` says more.

## For maintainers

The repository's About section should carry the `gemini-cli-extension` topic, which the [Gemini CLI extension gallery](https://geminicli.com/docs/extensions/releasing/#list-your-extension-in-the-gallery) uses to discover extensions. Check it is set, and keep it if the repository moves.

## Licence

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
