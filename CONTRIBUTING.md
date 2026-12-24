# Contributing

Thank you for helping TheOffice improve. This page covers the development setup, the checks every change must pass, and how to propose a change.

## Development setup

```sh
git clone https://github.com/lpalbou/TheOffice.git
cd TheOffice
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[test]"
npm install
npx playwright install chromium
```

Start the office from the repository with `.venv/bin/python -m theoffice.server --port 8780`, or with the installed `theoffice` command. Rooms are written under `projects/` in the directory you start from; the folder is ignored by Git.

## Running the checks

```sh
.venv/bin/python -m pytest -q          # the Python suite (about two thousand tests, eight to ten minutes)
npm run test:browser                   # the browser-side checks of the UI and the runner (needs Google Chrome installed)
```

The Python suite is the gate: a change is ready when it is green. Tests that drive a real browser or a real inference endpoint skip when the dependency is absent; the Node checks under `tests/*.mjs` drive installed Google Chrome and stop with a message when it is missing. Add tests beside the behaviour you change; a rule of the office without a test is not yet a rule.

## Repository layout

- `src/theoffice/` is the package: the engine, the server, the delivery path, the stations and the tool policies. `static/` holds the interface, `kits/` the runtime kits a product installs, `browser/` the Node runner that plays, listens to and watches products.
- `tests/` is the suite; `scripts/` holds maintenance tools such as the generator of `llms-full.txt`.
- `docs/` is the documentation set; `docs/backlog/` and `docs/adr/` hold the planning memory and the recorded decisions.

See [docs/architecture.md](docs/architecture.md) for how the pieces fit, [docs/api.md](docs/api.md) for the HTTP surface, and [docs/orchestration.md](docs/orchestration.md) for the delivery paradigm a change must respect.

## Proposing a change

1. Open an issue or pick a backlog item under `docs/backlog/planned/`, so the intent is written before the code.
2. Keep a change to one concern. Rules of the office are small, named and tested; a new tool for the agents comes with its adversarial probes (argument shapes, paths, concurrency, result sizes, retries).
3. Update the documentation in the same change: `README.md`, the topic page in `docs/`, `CHANGELOG.md`, and regenerate `llms-full.txt` with `scripts/build_llms_full.py`.
4. Open a pull request against `main` with a short description of what changed, who is affected and how it was verified.

## Style

Python 3.10 or newer, no formatter imposed, compact modules with a docstring that says what the module decides and why. Names say what things are; comments say why a rule exists. User-facing text addresses the reader directly and names what to do.

## Security and conduct

Report vulnerabilities as described in [SECURITY.md](SECURITY.md). Participation is governed by the [Code of Conduct](CODE_OF_CONDUCT.md).
