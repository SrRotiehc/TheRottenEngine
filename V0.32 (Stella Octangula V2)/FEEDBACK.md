# Stella Octangula V2 feedback and bug reports

Report reproducible engine problems or feature requests in the [GitHub issue tracker](https://github.com/SrRotiehc/TheRottenEngine/issues). Search existing issues first. Include the tested engine version, commit or module build, and platform.

## Bug report

Copy and fill in this template when opening an issue:

```text
TRE version, commit or module checksum (V0.32 / Stella Octangula V2):
Module path (tre.__file__, remove personal details):
Operating system and Python version:
Renderer (tre.gpuName()):
For display issues, include resolution, FPS cap, upscaling, Frame Gen mode, multiplier, realFPS and presentFPS.
Expected behavior:
Actual behavior:
Steps to reproduce:
Minimal self-contained Python example:
Error code and message (if applicable):
```

If you can reproduce the issue inside your application, create a local diagnostic with:

```python
import tre as be
be.bugReport("tre-report.json", description="Short reproduction description")
```

This writes **only a local file**. Review it and remove any private project information before choosing to attach it. Raw error messages are opt-in (`includeErrorText=True`), and may contain paths or other private data. Do not upload proprietary assets, account credentials, tokens, sensitive paths or unrelated logs. Use a small synthetic reproduction whenever possible.

## Feature request

- What are you trying to build?
- What does TRE already support, and what is missing?
- Proposed API example or desired behavior.
- Constraints: platform, compatibility, performance, use case.
- How would you verify that the new feature works?

A report is welcome even without a proposed fix. No automatic submission or telemetry is performed by the engine.
