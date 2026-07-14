# Security Policy

## Scope

`swim-cluster` is a teaching project and a **local, read-only monitoring tool**.
It observes cluster health; it never writes to or controls the nodes it watches.
It has no runtime dependencies (Python standard library only), which keeps the
attack surface small.

## Reporting a vulnerability

If you find a security issue, please report it privately rather than opening a
public issue:

- Use GitHub's **"Report a vulnerability"** (Security > Advisories) on this
  repository, or
- email the maintainer at the address in the git commit history.

Please include steps to reproduce and the affected version or commit. You can
expect an acknowledgement within a few days.

## Things to know when running it

- **The web dashboard has no authentication.** It binds to `127.0.0.1` by
  default, which is safe. If you pass `--web-host 0.0.0.0` (or any non-loopback
  address), you expose read-only cluster health to anyone who can reach that
  interface. Only do this on a trusted network, or put it behind a reverse proxy
  that adds authentication.
- **Node names and addresses are treated as untrusted input** in the dashboard:
  the browser view HTML-escapes them before rendering. Still, only point the
  monitor at nodes you control or trust.
- **The metrics scraper connects to the host and port you configure**, over
  plain `http://`, with short timeouts. This is by design (it is how the tool
  reaches a node's Prometheus endpoint); supply only addresses you intend to
  contact.

## Supported versions

This is a course project, so only the latest tagged release is maintained.
