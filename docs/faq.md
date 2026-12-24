# FAQ

Short answers to the questions people ask first. Longer explanations live in [Orchestration](orchestration.md), [Using the office](user-guide.md) and [Team delivery](team-delivery.md); fixes are in [Troubleshooting](troubleshooting.md).

## What is TheOffice?

A local server that runs a company of language-model agents, with roles, a board, reviews and an acceptance test, and shows them working in a 3D office. You give one brief; the team delivers a product; you decide at acceptance. See [Orchestration](orchestration.md).

## Is it a chat assistant or a coding agent?

Neither. There is no conversation to drive. The office schedules bounded runs along a fixed delivery path, and the agents' exchanges are typed records (tasks, reviews, verdicts) rather than a chat. You can still write to Theo or Cleo, and assign a task directly, at any time.

## What can it build?

Anything a browser can run from static files (games, tools, dashboards, books with their print layout, visual designs), programs that run in a sandbox with arguments and input, and documents. Build steps and server-backed applications are not previewed yet; see [Deliverables](deliverables.md).

## Which models work?

Any OpenAI-compatible `/v1` endpoint: local servers (LM Studio, Ollama, vLLM, oMLX, llama.cpp) and remote providers. Each seat can use its own endpoint, model and reasoning level, so a strong model can take the manager's seat while a local model builds. Original pictures need an endpoint that serves an image model. See [Getting started](getting-started.md#connect-a-model).

## How much does a product cost?

A complete product on the quality path runs through discovery, a proposal, a base, a slice and several content rounds, each item in its own run. For a browser game this is tens of millions of input tokens and a hundred or more tasks over a day or two of wall-clock time on a local model. The room shows its tokens, tasks and elapsed time in the footer, and you can cap rounds and spending. See [Orchestration](orchestration.md#pros-and-cons).

## Can I intervene while the team works?

Yes, and the office never asks you to. Write to Theo for a product question, write to Cleo to add to or correct your brief (her record gets a new revision and she looks again), assign a task with **＋ Task**, send feedback from the prototype with a screenshot, pause the room. Technical problems stay inside the team.

## Why is the customer never asked to decide?

Because a customer who must answer questions is a prompter, not a customer. Cleo holds the intent in the customer's own words and judges every proposal and build with it; the office puts no decision to the customer until the acceptance test. Her questions are advisory and never hold the room. See [Team delivery](team-delivery.md#the-customers-delegate).

## Does the team copy the references I attach?

No. References set density, mood and conventions; the team builds original content with its own name, world, cast, art and music. The customer's pictures are never sent to the image model.

## What is the "quality path" and can I skip it?

The default road of a new room: discovery, a proposal judged twice, a roadmap, a walking skeleton, a vertical slice, content rounds with a check after each, and a final the delegate accepts. It is designed for complete products judged by use. For a small piece of work, create the room and assign the task directly with **＋ Task**; the path's stages apply to the manager's planning, not to a task you give. See [Orchestration](orchestration.md#the-delivery-path).

## How many rooms can run at once, and how many calls?

As many rooms as you open; they share a worker pool and each endpoint's queue. Each endpoint has two live limits, simultaneous calls and in-flight input tokens. The right number of simultaneous calls is the server's, not the office's: measure its total generation rate at one, two and three calls and keep the highest. On one Apple-silicon server with a 57 GB model, two calls gave the highest total and a third slowed every call. See [Troubleshooting](troubleshooting.md#slow-turns-on-a-local-model) and [Configuration](configuration.md#input-and-memory-budgets).

## Why did the room go dark, or fall asleep?

Dark means the room's endpoint cannot be reached and the office's probe failed too; the backup power unit says what is down and offers **Restart the inferencer** and **Pick another endpoint**. Asleep means the provider refused for lack of quota; the room sleeps until the time the provider named and goes on at once if moved to another endpoint. See [Troubleshooting](troubleshooting.md).

## What happens on a restart?

Nothing is lost. Runs park at their next inference boundary; a task under way goes back to the board and its owner continues from the saved files; an interrupted review runs again; a message cut off is read again. Stop with Ctrl+C; runs may finish for up to 90 seconds.

## Where are my files?

Under `projects/<room>/` in the directory the office was started from: the team's files, `accepted-builds/` for what you accepted, `dossier/` for what you attached, and a hidden `.office.json` with the room's records. **Files** in the view toolbar opens the folder or downloads a ZIP.

## Does it need Google Chrome?

No. The browser runner uses Google Chrome when installed, otherwise the Chromium that `npx playwright install chromium` downloads.

## Can I run it on a server for several people?

The office is a local, single-owner application bound to loopback. It can sit behind an authenticated reverse proxy with `--public-origin` set, but it has no accounts and no hostile-tenant isolation between rooms. See [SECURITY.md](../SECURITY.md).

## What leaves my machine?

Model calls go to the endpoints you configured. Research tools fetch public web pages when a seat uses them. Nothing else: previews, the browser runner, the sound station and the sandbox run locally.

## Can I change the roles or add one?

Each seat's profile, tools, model and turn cap are editable from its workstation or Connections; the manager cannot be given implementation tools. The cast itself (six seats and their responsibilities) is fixed in this release.

## Where is the roadmap?

In [Project status](status.md) and the [backlog overview](backlog/overview.md). Release history is in [CHANGELOG.md](../CHANGELOG.md).
