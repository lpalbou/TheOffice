# Completed: The team looks at what it ships; browser_test reads what the model meant

## Metadata
- Created: 2026-11-10
- Status: Completed
- Completed: 2026-11-10 (main)

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None. Product rules kept: no silent fallbacks (every healed argument is said back in the result and as a `#FALLBACK` event); technical problems stay inside the team; no output cap.

## Context
Two observations from the R-Type room, both on the office's side.

1. Ada shipped `design/assets/palette.svg` with overlapping labels and nobody noticed: `read_file` returns SVG, HTML and Markdown as text, so no teammate ever saw what a file looks like. The customer's point was general: "solve the issue of how she would deliver other things in the future".
2. Mara wrote: "My serializer keeps mangling the expected key. I'll switch to evaluate-only checks." The trace showed why. The `browser_test` schema sent to the provider declared `expected` with **no type** and advertised an `expected_value` alias; qwen filled one slot per JSON type (`expected_value_string`, `expected_value_boolean`, `expected_value_null`, …) and Riley invented `expected_value_is`. Earlier in the day Mara sent readable command strings (`count svg == 5`, `viewport 1280x900`) that the office rejected outright, nine times in a row, until she JSON-encoded each object by hand. Neither was a model defect the office could not absorb.

## Current code reality (at completion)
- **`render_file(path, width=1100, height=620)`** (`engine.py`, `render-file.mjs`): every teammate in a task, review or peer-review run can look at what a project file renders to. SVG, HTML and Markdown are drawn in headless Chrome (HTML from the file's preview-site origin, so modules and root paths resolve; Markdown through the office's own `static/markdown.js`); images are attached as they are. The picture is saved under `.qa/renders/<sha1>.png`, attached to the model's next turn like `read_file` images, and recorded as task evidence `{'kind':'render', ...}`. Page errors and refused external requests are reported with the picture. Rendering runs outside the office lock. `/api/qa-image` serves render pictures as well as browser frames. Saved projects gain the tool wherever `read_file` was granted (`render_tools_version`).
- **Role rules** (`engine.ROLES`): Ada looks at every visual file she creates or changes with `render_file` and fixes what she sees before publishing; Riley judges the picture of every visual deliverable and document before `finish_review` ("reading the source is not visual verification"). Outgoing texts are in `role_history.PREVIOUS_PERSONALITIES`.
- **`browser_actions.py`** (self-healing arguments, used by the `browser_test` tool): a whole-array JSON string, JSON-encoded action objects and command strings (`viewport 1280x900`, `count svg == 5`, `text body 'closed palette'`, `click #start`, `press Enter`, `fill #name 'Ada'`, `wait 300`, `evaluate: expr`, `assert: expr == "TITLE"`, `visible .hud`, `reload`) are read into action objects; action aliases (`type`→`fill`, `eval`→`evaluate`, `tap`→`click`, …) and key aliases (`target`→`selector`, `script`→`expression`, `expected`→`value` for count/text/fill, `value: "960x600"` for viewport) are resolved; an assert without `expected` takes any single invented `expect*` key, resolves a one-slot-per-type family to the value the model meant (slot echoes `expected_value_true: true` and fillers `null`, `"undefined"`, `"n/a"`, `0` are ignored), asserts "the expression is true" when only fillers remain, and with two real candidates runs as `evaluate` and is judged after the run against either value (`judge`). Everything healed is listed in the result's `warnings` and in a `#FALLBACK` room event; only the unreadable is rejected, with the exact shape to send.
- **Schema** (`engine.py`, `browser_test._tool_definition`): `expected` is typed (`string | number | boolean | null | array | object`), the `expected_value` alias is gone from the schema and docstring (still accepted silently), and action items declare `additionalProperties: false`.

## Scope / Non-goals
Visual self-check and lenient browser arguments. Not: rendering with external fonts or libraries (renders are network-free; `browser_test` allows HTTPS subresources, so a page using web fonts renders with fallback fonts here); showing render pictures on the workstation Desk (the evidence entry carries what the UI needs).

## Validation
- `tests/test_render_file.py` (10): SVG text drawn, attached and recorded; a redrawn file replaces its older picture; HTML renders through its preview origin, snapshot sites included; a throwing page reports the error and still attaches its picture; Markdown headings render as the workstation shows them; images attach as they are; plain errors for missing, unsupported and outside files; the next turn sees the picture and the office stays responsive; the tool exists in task, review and peer-review runs only; saved projects gain it. Each part was removed once (16 removals) and the suite went red each time.
- `tests/test_browser_actions.py` (7): the command grammar (13 cases), unreadable strings rejected with the shape to send, JSON decoding, invented key, one-slot-per-type family (meant value, fillers only, two candidates judged after the run), action and key aliases, the unreadable still rejected.
- `tests/test_browser_contract.py`, `tests/test_browser_contract_adversarial.py`, `tests/test_checkins.py` updated for the lenient reading (an unreadable string is still an error before the browser launches).
- Full Python suite: 306 passed before `render_file` merged, 316 after.
