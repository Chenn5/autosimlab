# AGENTS.md

## Project goal
Refactor this project so parameter recommendation logic is separated from CP2K input rendering.

## Architecture invariants
- Do not change the meaning of canonical task_id.
- Do not rewrite task mapping unless explicitly required.
- Add a policy layer between resolution/mapping and renderer.
- Renderer should become a pure translation layer from structured policy output to CP2K input blocks.
- Preserve current behavior unless a change is explicitly required by the refactor plan.

## Required new concepts
- PolicyInput
- PolicyOutput
- ProvenanceEntry
- Validation
- Parameter registry with owner_class / merge_mode / render_slot

## Current target migration
Move decision logic out of helpers like:
- assembledCode
- baseMgrid
- qsBlock
- scfBlock
- printBlock
- taskTopLevel
- warningLines

## Implementation rules
- Work in PR-sized increments.
- Prefer additive refactors before deletions.
- Keep compatibility with current HTML/UI behavior first; normalize later.
- Add or update tests whenever behavior moves layers.
- If behavior is intentionally changed, document it in the PR summary and tests.

## Done means
- Policy layer exists and is wired in.
- Renderer no longer owns parameter decision logic.
- Existing recipes/golden cases still pass or have explicitly documented changes.
- Validations are structured, not plain warning strings.
- UI cards read provenance instead of recomputing values.

## Verification
- Run the project test suite.
- Run any lint/typecheck commands used by this repo.
- Summarize changed files, new abstractions, risks, and follow-up work.