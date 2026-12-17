GOAL: Publish 5 tools (crosspack, lanledger, skillpi, verifykit, mcp-doctor) to PyPI as separate packages from a single monorepo.
DONE WHEN: `pip install lanledger` works end-to-end from a clean machine, and the other 4 are tagged for release the same way.
OUT OF SCOPE: Marketing, new features, renames of the tools themselves, docs beyond a one-paragraph README per package.
NON-NEGOTIABLE: Each package has its own pyproject.toml, its own version, its own CHANGELOG. Shared code goes in a `common/` package or stays duplicated — do not block on sharing. PyPI name may differ from folder name only where the natural name is taken (verifykit → realmer-verifykit pattern). CLI entry point stays the folder name.
IF A PROMPT CONFLICTS WITH THIS FILE: Push back before acting.
