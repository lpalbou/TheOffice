# Previewing and running the team's work

The team should structure its work the way the problem needs: small modules, separate data and assets, a web app or a program. This page explains how the office then lets QA and you try that work. For the bigger picture, see [Architecture](architecture.md).

## Web results

The owner publishes an HTML entry with `publish_preview`. The office serves the project as a **site at the root of its own loopback origin**:

- ES modules, dynamic imports, workers and WebAssembly load normally, including root-absolute paths such as `/js/main.js`.
- The app can fetch its own files (`fetch('/data/level1.json')`) and use `blob:` and `data:` URLs.
- `localStorage` and IndexedDB belong to that site alone, and a site keeps its port across office restarts, so stored data survives a restart.
- Single-page apps work: an `index.html` entry opens as its folder (`/`, `/game/`), and a deep link such as `/game/level/2` loads the nearest `index.html`.
- Accepted builds and approved designs run as their own sites, so their paths resolve to the saved copy. They read your attachments from the project at `/dossier/`.

The site may connect only to its own origin; other network connections are refused. Libraries, fonts and media from HTTPS hosts may be loaded with `<script>`, `<link>`, `<img>` and similar tags. Service workers are not installed in previews. Browsers share cookies across all ports of `127.0.0.1`, so cookies are common to every preview; prefer `localStorage` for per-app data.

Same-site `<object>` and `<embed>` resources, including SVG specimens, may load. Cross-origin object/embed resources remain blocked. Static SVG pictures should normally use `<img>` and a responsive `viewBox`; inspect them inside their presentation at narrow and wide sizes.

In the office, previews are embedded with their own origin. You can open any preview in a separate tab. **Feedback** on the prototype monitor (the relaunch button beside the zoom button reloads the prototype from its published files when it crashed) captures the current view; only the office page can request that capture.

**QA**: Riley's `browser_test` drives headless Chrome on the same site, with the same HTTPS libraries, fonts and media available. The runner treats JavaScript exceptions, console errors, enforced content-policy violations, failed requests, HTTP errors, undecodable images and unloaded embedded SVGs as failures, even when page-text assertions passed. Cancelled requests from deliberate navigation are ignored. An expected security refusal is evidence of isolation but is still an error-bearing page test, not a clean presentation check.

## Programs and other non-web results

Command-line tools, scripts, data pipelines, terminal programs and libraries with a demo are published with `publish_program`:

```text
publish_program(command="python3 main.py", instructions="Pass a level number; it prints the solved grid.", build_command="", timeout_seconds=60)
```

- `command` is an argument list, not a shell line: `python3 main.py --fast`. Put pipelines or several steps in a script and run that script.
- `build_command` (optional) runs before each run, for example a compile step. If it fails, the program is not run; QA sees the build output, and you see a plain explanation.
- `python3` uses the Python environment running Office, including its virtual environment when present. `node` and `npm` use available host interpreters. The interpreter installations are available read-only; the run's home and caches are private to its disposable copy. Installing packages needs network access: enable **Program network access → ON** in **Room settings** for that room. A project can declare a different interpreter explicitly when it is accessible within the sandbox.
- `timeout_seconds` (default 60, at most 900) limits each sandbox check, including QA and the customer’s **Run it** panel.

QA and **Run it** checks happen in a **disposable copy** of the project inside the OS sandbox:

- The program can read and write only inside its copy. It never changes the project files, so QA verdicts stay bound to the files that were reviewed.
- Programs and build steps have no network access by default. **Room settings → Program network access → ON** enables localhost, LAN and internet connections for subsequent runs in that room, including QA and customer runs of saved builds. Turning it OFF restores network denial for subsequent runs; a run already started keeps its original setting. File sandboxing remains enabled. Office API and allocated preview ports stay blocked on macOS; hosts without port-filter enforcement refuse these network-enabled runs. Web research remains available with either setting. Programs receive a minimal environment with no office credentials and a home folder inside the copy (so tools can keep caches there).
- CPU time, file sizes and captured output are limited; processes left running when the program ends are stopped.
- The files the program creates or changes are reported back (path and size; small text files in full).
- Your attachments are available under `dossier/`.
- A run that exceeds its time limit is stopped and reported as stopped, never as passed.

**QA**: Riley's `run_program(args, stdin, expect_output, expect_exit, timeout_seconds)` records the exit code, output and produced files as evidence. `expect_exit` allows negative tests (for example a usage error that must exit with 2). A program result can pass review only when the latest run passes and asserts output or an interactive terminal screen. For terminal applications, `terminal_actions` can wait for screen text, send input, assert visible text and wait for exit using a real PTY in the same sandboxed copy. A scripted terminal pass requires a screen assertion; typed input is not echoed automatically. The report retains the observed screen, bounded transcript and assertion results. This checks terminal behavior, not visual aesthetics.

**You**: results with a program show a **Run it** panel in the task, in the acceptance test (where a web result shows its preview) and in the accepted product. Enter optional arguments and input, then read what the program printed and produced. The acceptance test and the accepted product run the saved snapshot, not later edits. If a program cannot run in the office, you are told so in plain words; the cause is recorded for the team in the project events.

## Task results and final solutions

A published artifact is a task result by default (`delivery_scope="task"`). Human acceptance saves that task's frozen build; it does not certify the project. Proposal and receipt wording distinguishes task approval from final acceptance and identifies remaining work. Meeting-generated tasks stay internal.

Only Theo can use the team `create_task` tool to designate `delivery_scope="final"`. It must be a customer application with explicit product acceptance criteria. Before QA passes a final candidate, the customer sees it, or it is accepted, other project work must be done/cancelled and QA coverage gaps must be resolved. A published test runner, probe or explicit mock-smoke entry cannot serve as the final solution. The current task and its own architect escalation are excluded from the open-work check. Normal source-bound QA and human acceptance are still required. The main heading **Final solution proposed** and the **Accept final solution** button identify this decision. A final designation is a manager proposal, not an automated proof that its criteria fully represent the customer's request.

Delivery snapshots store `delivery_scope` and `task_title`. Older saved deliveries without scope display as task results; Office never infers finality from an empty queue, the latest timestamp, a successful smoke command or a project-wide ZIP. Only final acceptance triggers a final-delivery celebration.

## Project computer and expert terminal

The central computer (**Prototype** in the dock) has three views:

- **Solution** defaults to the latest runnable customer application, including work in progress. Increments the team accepts itself all republish one entry (the application's page, or its command when it has no page); that entry is listed once, as **Working copy**, under the task that is open on it, so feedback reaches work in progress. It is the live working tree, not a frozen build: only a result presented to you for acceptance is frozen. Earlier increments of that entry, and documents that published the application's page as their own, are not listed again; a design always is. A solution you accepted opens its accepted build (`accepted-builds/…`, served from its own address), not the live files, and work that continues on the same entry is listed beside it as the working copy. Feedback sent from the working copy goes to the open task on it (the named integration task even before it has published, else an open application task built on the last increment), so a finished increment is not reopened. Documents and designs have their own labelled group. Internal probes, verification programs, explicit mock smoke entries and test runners are hidden behind the **Internal tools** checkbox; even a customer-labelled unittest command is not offered as the solution. There is an explicit empty state when no real solution entry exists. A web preview keeps its Feedback and relaunch controls, and has **Full screen** (the application frame alone, through the browser's full-screen mode) and **Open in new tab ↗**. The keyboard is handed back to the page after any of the computer's controls took it: the office focuses the frame and the preview bridge (`src/theoffice/static/preview-capture.js`) restores the element the page had focused, or its first focusable canvas, so a page that listens on one element keeps hearing keys. The office moves the keyboard only for what you just did: never while a text field, the terminal, the feedback form or a dialog has it, never after you chose in the list with the keyboard, and after a load only if the focus is still where you left it. Both engines are covered by `tests/computer-keyboard-browser.mjs` (Chromium, and WebKit when its Playwright build is installed). A program shows its published command, instructions and optional extra arguments; **Run solution** starts the customer application in an interactive terminal in the live working project. **Restart solution** stops the previous session and launches again. Merely opening the computer never launches a new program. A task with both a page and a program opens on the page, alone and at the pane's full height; **Program console** switches to the program's launch bar and terminal, and **Back to the page** returns. The two are never stacked.
- **Files** searches the working file list and opens code, Markdown, images and other supported documents inside the monitor. **Refresh** includes files you create in the terminal. Hidden files, dependency directories and saved copies are omitted; lists stop at 2,000 files, and text viewing stops at 500 KB. Use the shell for the full tree or larger files. **Project dossier** opens the project's reference materials.
- **Expert terminal** opens the owner's interactive shell in this project. It supports terminal applications, REPLs, colours, command history, persistent `cd`, input, Ctrl-C and resizing. It has the Office user's host permissions and environment, including network and filesystem access outside the project. File edits affect the live working tree. The project's `.venv/bin` (when present) and Office's interpreter directory precede the inherited search path. No packages are installed automatically.

The live Solution terminal has the same host authority as Expert terminal. Its optional build command runs before the published command; a failed build prevents launch. When you explicitly select an internal program, its button says **Run internal tool**. The task's sandbox check remains under **Command, instructions & sandbox check**, and QA, acceptance tests and accepted snapshots retain their existing sandboxed runner. Room network settings apply to those sandboxed checks; owner terminals use host networking. Launching a program does not certify that the project is complete or that its backend is available.

Solution sessions and Expert sessions are separate and bound to the originating project. They survive changing views/rooms and reconnect after a page reload in the same browser tab. **End session** stops the shell and attached foreground/background jobs. **New shell** replaces the Expert session. Closing the computer leaves its sessions running. Closing or disconnecting the browser starts a two-minute lease; reconnect within it to continue. Office shutdown ends all sessions, and sessions do not survive a server restart. Detached daemon processes that create their own OS session are outside job-control cleanup.

Terminals currently require macOS or Linux. The browser uses locally bundled xterm.js and FitAddon; no CDN is required. The server keeps up to 2 MiB of output per session for reconnect (with an explicit notice if older output was lost), while the terminal keeps 10,000 scrollback lines. Terminal input/output is never written into room history or `.office.json`. The Office has a maximum of 32 simultaneously running terminal sessions. Keep the Office server on a trusted interface: this owner-only UI controls a real shell.

## Designs

Ada's visual work (sprites and animation frames, illustrations, icons, palettes, typography, specimen sheets, art direction and a design presentation) is a task of type **design**, alongside **application** (a web app or program people use) and **document** (Markdown or text). Theo gives each task its type when he creates it.

**How each type is delivered**: the task's request ends with it, and check-ins repeat it. An application publishes a page (`publish_preview`) or a program (`publish_program`); a design publishes its presentation, an HTML page under `design/` that shows its visuals; a document is written, looked at with `render_file` and summarised at the end of the run, with no publish step: QA reads the file. When a design's or a document's run stops for a technical reason after its files are written, they go to QA as they stand, as a published result does.

**On the wall**: each of Ada's designs shows the files its runs wrote, and the page it published when no other task wrote that page (a product page she published to show an audit stays the engineer's); never a file it only read or looked at. A file several of her tasks wrote appears once, under the latest of them that wrote it, and a page's picture is attached only when the design wrote that page. Every print of the current designs hangs: the prints shrink to fit the board in as many rows and columns as their number needs, down to a third of the size twelve prints had; beyond 75 prints at that size, the first 74 hang and a **Previous designs** print opens the Designs list.

**Current, superseded, retired, rejected**: the wall shows only current designs. Each entry of `state.designs` carries `status` with `status_reason`, `status_at` and `status_by` (`Ada`, `Theo`, `You`, or `Office` for what the office works out), its `id` (`task:<id>`, `approved:<snapshot folder>` or `outside`) and `previous_files` (the files that left it, each with its own status and reason):

- **superseded**: every file it showed belongs to a newer design. Each live file belongs to its latest claim: a write by one of Ada's tasks, your acceptance of a design that delivers it (`design_contract.approved_at`), or your restoring of a superseded design. So a later task that writes the same file takes it, and so does an accepted design that delivers it ("Replaced by #20 “HUD specimen”, which wrote design/dragon-specimen.html again"; "Replaced by the approved design #7 v2 “Look”, which delivers design/hero.svg"). An approved snapshot keeps its own frozen files; it is superseded only when later acceptances deliver every file it delivers, such as a newer approved version of the same work.
- **retired**: Ada or Theo took it off the wall with `retire_design(task_id=N, reason="…")` (every design of that task) or `retire_design(path="…", reason="…")` (one print; a design whose every print is retired is retired). The reason is a sentence you read. Only Ada and Theo have the tool: in their task runs and conversations with you, and in Theo's board audit.
- **rejected**: you requested changes on one of Ada's tasks in review; Riley's change requests and the team's own recoveries are not rejections.

A retirement or a rejection holds until the design's own work writes a file again (a new version of it) or you restore it. **Designs** in the view toolbar frames the designs with their list beside it (the wall's framing makes room for it; the list folds to its header): the current designs, a click opening one full size, then **Previous designs (N)**, folded, with each design's status, reason, date, author and files, and each print retired on its own, each with **Restore** (`POST /api/design {design | task_id | path, action: "restore"}`). A restored superseded design takes its files back, so the newer design that had them may be superseded in turn, until a design writes them again; restoring a design brings back its retired prints. The records are kept with the room (`project.design_status`: `{status, reason, at, by[, reclaim]}` by `task:<id>`, `approved:<folder>`, `outside` or `path:<file>`), and each change is a room event of kind `design`.

Theo's board audit lists the designs on the wall and asks him to retire each obsolete one (an earlier take a later design replaced, a study whose purpose is served, a direction you moved away from) and to keep what the product still uses; a message of yours asking Ada or Theo to review the designs carries the same list and request.

**QA**: a design is looked at, not played. Riley passes it after looking at every visual it delivered (each SVG, PNG, JPEG or WebP the task wrote) with `render_file` in that review; when the design has an HTML presentation, she also opens it once with `browser_test`, which must pass, with no click or keyboard step required. A problem she sees in a picture is a defect for Ada to fix. An application still needs a passing `browser_test` that interacts with it and checks the result.

Ada's open tasks saved as applications before this type existed are reviewed as designs when their presentation is under `design/`, or when everything they changed is visuals, Markdown notes or JSON asset data (their HTML presentation included); work with scripts or styles stays an application. The room is told each time.

**When QA cannot finish**: a review that stops before its verdict (it kept going without converging, or ran out of room) runs once more with the team's last direction; if that stops too, Mara takes the verification over. Meanwhile the delivered files count as delivered for work that builds on them; the architecture and a design awaiting your approval still wait for their verdict.

## Looking at what the team ships

Reading a file's source does not show whether it looks right: overlapping labels in an SVG or a page that renders blank read as valid text. Every teammate can look at a file the way people will see it with `render_file`, which draws it in headless Chrome and attaches the picture to the agent's next model turn:

```text
render_file(path="design/palette.svg", width=1100, height=620)
```

- **HTML** pages open from their preview site, so the project's modules, data, assets and fonts load exactly as in the product. A page inside an accepted build or approved design opens from that snapshot's own site.
- **SVG** files are drawn as an image scaled to fit the picture, as products and the workstation show SVG assets; the result reports the drawing's own size, and an SVG that cannot be drawn reports why (for example the XML error and its line).
- **Markdown** documents go through the office's own Markdown viewer, so the picture is what you see in the workstation; the result lists the headings it recognised.
- **PNG, JPEG and WebP** images are attached as they are, with their pixel size.

`width` and `height` set the picture size (240–2560 × 200–1600 pixels); the result says when a page is larger than the picture. Errors a page reports while loading are returned with its picture, which is still attached. Renders load nothing from outside the project: requests to other hosts are refused and listed in the result. A render stops after 20 seconds. Other file types are refused with the list of supported ones.

A review cannot pass with unresolved errors in its latest render of a file at a given viewport, or with errors in its latest browser check. Rendering an SVG separately does not clear errors in the HTML page that embeds it; a clean rerender of that page/viewport is required. Report **blocked** when verification is unavailable, or **changes_requested** for a demonstrated defect. Listing the failure in coverage gaps does not permit a pass. Visual judgment is still required: automated loading checks do not certify layout, readability or design quality.

Pictures are saved in the project's hidden `.qa/renders/` folder and recorded in the task's evidence (`kind: render`, with the file, the picture, its size and any page errors). Teammates have `render_file` in task, review and peer-review runs, Theo included, and to look something up when they answer a message or a consultation; it is not used in meetings or chats.

## Every diagram must render

A Mermaid diagram that does not parse reads as valid text and draws as an error on the wall. The office checks each one itself: `check-diagrams.mjs` draws every ` ```mermaid ` fence with the office's own pipeline (the workstation's Markdown code and the bundled Mermaid, exactly as the room's wall draws it) in headless Chrome.

- **When a file is written**: after a teammate's `write_file` or `edit_file` on a Markdown file with a mermaid fence, or on any file of the architecture (`docs/architecture.md` and its parts, checked as one document), the write result ends with the outcome, for example:

  ```text
  Diagrams: 3 of 4 render in the architecture; diagram 2 “Key flows” (docs/architecture.md line 31): Parse error on line 8: ...>>S: Tick dtMs; move, collide, eat S-- unexpected ',' (expected '()', 'SOLID_OPEN_ARROW', …). The agreement round and Riley's review wait until every diagram renders: fix each one now with edit_file.
  ```

  The line is the file's, worked out from the line Mermaid names inside the diagram, so the author can fix it in the same run.
- **The architecture's agreement round** starts only when every diagram of the architecture renders. When Mara ends a run on the architecture with a diagram that does not, she is told which one and why and keeps working, twice per run; if it still does not render, the run stops and the team's technical recovery takes it over: Theo restarts the work, asked to name each failing diagram, and the next run is checked the same way. You are never asked to fix it. The reviewers' prompt says whether the office could check every diagram.
- **Reviews**: Riley cannot pass the architecture, a document or a design while one of its diagrams (in the Markdown files it delivered, or the architecture's files) does not render; the refusal names each diagram and tells her to request changes.
- **Cost**: a verdict is kept for the diagram's source, so only a fence whose source changed is drawn again, and a write that changes no fence costs nothing. One check launches Chrome once for every new diagram, draws for at most 15 seconds and keeps what it judged (the rest is checked next time), and is stopped after 20 seconds.
- **No silent pass**: a check that cannot run (Node.js or Chrome missing, the checker failing, the 20 seconds passing) is reported as `diagram check unavailable: <reason>`; those diagrams do not count as rendering, the reviewers are asked to look at them, and they are checked again next time.

`state.architecture.diagrams[i]` carries the office's last verdict as `ok` (`true`, `false`, or `null` before any check or when it could not run) and `error` (Mermaid's error, or `diagram check unavailable: …`), so the wall's "could not be drawn" and the engine agree.

## Not hosted yet

The office does not yet manage long-running servers or backends behind a preview, web build steps that produce a hosted site, or desktop windows. Owners can start processes manually in Expert terminal; automatic backend lifecycle and preview routing remain unimplemented. Interactive QA terminal scripting also remains planned. The team reports a need for one as an office limitation rather than working around it. The roadmap is in [Project status](status.md).

## Reproducing endpoint image failures

`scripts/repro_endpoint_image.py` sends one small text request and one synthetic PNG request using only the Python standard library. Set `OFFICE_API_KEY` in the environment if needed; the script never takes a key argument or prints the credential. Example:

```sh
python3 scripts/repro_endpoint_image.py --base-url http://192.168.1.7:8086/v1 --model qwen3.8-flash-next-iq3_s --timeout 45
```

Both calls must complete before comparing text and image support. `/models` success does not prove inference readiness; a timeout proves neither that images work nor that they are unsupported. The November14 bounded Forge probes reached metadata but timed out on both inference paths. Office image support remains enabled. See backlog0353 for the attempt history and remaining backend evidence.
