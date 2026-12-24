# Planned: The art station gets a connection of its own: an image endpoint per installation and per room, separate from the text endpoint

## Metadata
- Created: 2026-12-24
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: none specific; `art_station.py` and `Office.art_model` hold the rule today.
- ADR impact: none expected; the station's rules (original prompts, caps, atlases) do not change, only where its pictures come from.

## Context
The art station has no connection of its own. `Office.art_model` (engine.py) takes the room's text endpoint and asks
`art_station.model_for` for an image model: the endpoint's `image_model` field, else the first id the office knows
(`gpt-image-2`, `gpt-image-1.5`, `gpt-image-1`) on that endpoint's discovered model list, else the `OFFICE_IMAGE_MODEL`
environment variable. `make_image` then sends the request to the URL and key of the calling seat's configuration
(`run_config(a)`). What an owner can set today: nothing in Connections (no field, no row); `OFFICE_IMAGE_MODEL` names a
model id for the whole installation, but the request still goes to the text endpoint; the `image_model` field is read
but no route writes it (`save_endpoint` rebuilds an endpoint from fixed keys). The only second backend is the machine's
own generator (`OFFICE_IMAGE_LOCAL_MODEL`, MLX-Gen), chosen by the environment for the whole installation.

Consequences seen on 23 and 24 December in the showpiece rooms (The Hollow Crown, Aurora Front · art 3: 53 and 79
pictures made through the relay's `gpt-image-2` on the 22nd): when the relay's accounts reached their weekly limit and
every seat was moved to oMLX, the art station went with the text model. oMLX lists no image model, so pictures can only
come from the local generator; a room cannot keep a keyed image provider while its text runs on a local server, nor the
reverse. And because the model is read from the room's endpoint while the URL comes from the seat's, a room whose seats
override their endpoint can resolve `gpt-image-2` and send the request to a server that has no such model.

## Plan
1. An **image connection** in the installation's settings, separate from the text endpoints: name, base URL, key (kept in
   `.endpoint-keys.json` like the others), model id, and the API shape (OpenAI images, generations and edits; or the
   local generator). Several may exist; one is the installation's default.
2. A room chooses its image connection in **This room's model** and in the creation dialog, default the installation's; a
   seat's text override never changes it. `Office.art_model` resolves from that choice, and `make_image` sends to that
   connection's URL and key, never to the seat's text endpoint.
3. Discovery for an image connection: the model list when the server gives one, else a one-pixel test picture; **Save &
   test** reports it, and the room says in its conversation when the station opens or closes.
4. Compatibility: an installation with no image connection keeps today's resolution (the room endpoint's known image id,
   `OFFICE_IMAGE_MODEL`, the local generator), so existing rooms change nothing; `OFFICE_IMAGE_BASE_URL` and
   `OFFICE_IMAGE_API_KEY` seed the default connection the way `OFFICE_BASE_URL` does for text.
5. Tests: the resolution order; the URL and key `make_image` uses are the image connection's even when the seat overrides
   its text endpoint; a room with no connection anywhere gets `NO_MODEL`'s text; the key never appears in the polled
   state or in a project file; a settings file from before this item loads unchanged.

## Acceptance
- From Connections, per room and with no environment variable, an owner runs text on a local server and pictures on a
  keyed provider, or the reverse.
- Moving every seat to another text endpoint changes nothing at the art station.
- The suite covers the resolution order and the key's confinement; `docs/configuration.md` and the art station section
  of `docs/team-delivery.md` describe the connection.
