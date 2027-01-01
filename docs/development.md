# Development

No installation is needed. Clone, then run `python run.py` or the tests.

## Tests

Any of these, from the project folder:

```bash
python -m unittest                  # everything
python -m unittest tests.test_web   # one file
python tests/test_web.py            # the same, run directly
pytest                              # if you have pytest
```

In VS Code the tests appear in the **Testing** panel.

| File | Covers |
| --- | --- |
| `tests/data/scenarios.jsonl` | Example conversations and the lines expected |
| `tests/test_understanding.py` | What sentences are understood as |
| `tests/test_session.py` | Evidence, saving, taking words back |
| `tests/test_web.py` | Sessions, storage, HTTP checks |
| `tests/test_cli.py` | Command line |

## Teaching it a new phrasing

1. Write a failing test with the exact sentence, in
   `tests/test_understanding.py`.
2. Change the rule. Start in `lines.py` (kind), `when.py` (dates and times),
   `details.py` (people, money, items) or `segments.py` (splitting).
3. Run all tests. Rules overlap, so a fix for one sentence can break another.
4. Try a few sentences that look similar but mean something else. "Pick up the
   milk" and "pick up the kids" are why this step exists.

## Automated checks

`.github/workflows/ci.yml` runs on every pull request: the tests on Windows and
Linux with Python 3.10 and 3.13, a check that `python run.py --help` runs from a
fresh clone (it does not start the server), a script syntax check and an
installation check.

## Releasing

1. Move the `CHANGELOG.md` entries under a new version and date.
2. Set the same version in `pyproject.toml`, `src/voice_agent/__init__.py` and
   `docs/openapi.yaml`.
3. Merge, then tag: `git tag v0.1.0 && git push origin v0.1.0`.

## Publishing the wiki

The pages in `docs/wiki/` are the source for the GitHub wiki. GitHub creates the
wiki repository only after a first page is made in the browser (**Wiki** tab,
**Create the first page**). After that:

```bash
git clone https://github.com/JawadulHadi/voicedesk-ai.wiki.git
cp docs/wiki/*.md voicedesk-ai.wiki/
cd voicedesk-ai.wiki && git add . && git commit -m "Update wiki" && git push
```

On a free GitHub plan, a wiki is available for public repositories only.
