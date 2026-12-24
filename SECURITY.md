# Security

## Reporting a vulnerability

Report vulnerabilities privately through GitHub's security advisories on the repository (Security → Report a vulnerability) rather than in a public issue. There is no dedicated security contact yet; the maintainer reads advisories and answers within a reasonable time.

Please include the version or commit, the configuration involved (endpoint, origin mode, reverse proxy), the steps to reproduce and the impact you observed.

## Support boundaries

TheOffice is a local server for an owner's machine or private network. Its threat model is:

- The office binds to loopback by default. Exposing it beyond the machine is a deployment choice; put it behind an authenticated reverse proxy and set `--public-origin` so preview origins are right.
- Endpoint keys are kept in `.endpoint-keys.json` beside the rooms, mode 600, never in room state or the public configuration. Environment credentials stay bound to the endpoint URL they were given for.
- Agents write only inside their room's workspace; paths outside, hidden paths and the office's own folders are refused by the tools. Programs a room runs execute in a sandbox with network access off unless a room enables it.
- Preview sites run on their own loopback ports; `--preview-cors` chooses who may read them cross-origin.
- Products the agents build are untrusted code: open them in the office's preview, not from a privileged context.

## Disclosure

Fixes ship in the next release with a `CHANGELOG.md` entry that names the affected versions and the mitigation. Credit is given to reporters who wish it.
