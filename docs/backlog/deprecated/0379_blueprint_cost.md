# Deprecated: Bound Blueprint rebuild work on shared dependency graphs

## Metadata
- Created: 2026-12-12
- Status: Deprecated
- Deprecated: 2026-12-12
- Completed: N/A
- Suggested priority: P2

## Context and current code reality
Large branching graphs repeat the same traversal. `static/blueprint.js` 9–12 searches the task array and copies a visited set per dependency path. `static/app.js` 611 syncs even away from Blueprint. A synthetic 21-node complete acyclic graph yields 2,097,151 recursive calls. This is a stress case.

See the [room review](../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## Proposed direction
Index nodes, reuse computed depth for acyclic regions and preserve explicit cycle handling. Defer hidden layout work and rebuild only when fields relevant to the graph change. Verify resource disposal and selection.

## Dependencies, non-goals and ADR status
Coordinate with 0374 and 0354. No changes to scheduling, graph authority or task limits. No ADR change expected.

## Promotion and validation
Instrument chain, diamond, dense, missing-edge and cyclic fixtures in `tests/blueprint-browser.mjs` or a companion unit test. Compare traversal counts and frame times. Require correct levels, bounded visits, no repeated rebuild on evidence-only updates, and fresh rendering on entry.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.

## Deprecation report

On 2026-12-12 the user authorized removing Blueprint. The dock entry, renderer and background rebuild were removed. The optimization has no remaining target. The scheduler still uses task dependencies and task briefs retain prerequisite links. No ADR change. Former path was `proposed/room-review/0379_blueprint_cost.md`. The remaining proposal to explain blockers is [0374](../proposed/room-review/0374_blueprint_readability.md).
