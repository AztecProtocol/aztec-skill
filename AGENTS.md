# Agent instructions

- To change, correct, extend or review the Aztec v6 Skill, read `skills/aztec-v6-maintainer/SKILL.md` first and follow it. It holds the rules every change must keep, and which reference file to read for each kind of change.
- To build on Aztec, use the skill itself: `skills/aztec-v6/SKILL.md`. Open the maintainer skill only when changing the skill.
- Before handing back a change, run `bash tools/check-all.sh --ci`. Nothing new may fail.
- Never put a suspected security bug in a public issue, pull request, commit message or test name; §24.2 of the skill says where to report it.
- Human contributors' guide: `CONTRIBUTING.md`. Install and update instructions for users: `README.md`.
