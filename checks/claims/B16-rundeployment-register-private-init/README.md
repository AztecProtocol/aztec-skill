B16: runDeployment with a private-only contract in 'register' mode (no tx) whose private initializer is then called by an action; controls: an uninitialised register-mode contract and a 'publish'-mode one. Run: aztec compile in contract/, then ../_harness/run.sh check.mjs against a local network.

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §14.1 "Deploying a contract".
