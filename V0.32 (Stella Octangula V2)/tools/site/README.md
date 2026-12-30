# Local TRE documentation landing page

This static source is a preview for a future public documentation site. It
does not publish anything. No build, network dependency, JavaScript or
tracking is needed.

From the repository root, run:
```sh
python3 -m http.server 8000 --bind 127.0.0.1
```

Open `http://127.0.0.1:8000/V0.32%20%28Stella%20Octangula%20V2%29/tools/site/`. Stop the local server
with Ctrl+C. Relative links target the existing engine files; keep the
repository directory layout. See [SYSTEM_HELPERS.md](../SYSTEM_HELPERS.md)
for hosting and future distribution decisions.

Before any public deployment, review version claims and use immutable links
for supported release binaries, verify third-party notice delivery and obtain
maintainer approval of the destination. The web and Android descriptions are
experimental status summaries, not supported runtime feature lists.
