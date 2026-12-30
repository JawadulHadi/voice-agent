# Contributing

Thank you for helping. The most useful contribution is a sentence it got wrong.

## Report a problem

Open an issue with the **Wrong or missing line** form: what you said, what it
wrote, and what you expected. Remove private details.

## Make a change

1. Branch from `main`: `git switch -c fix/short-description`.
2. Write a failing test first. See [Development](docs/development.md).
3. Make the smallest change that passes it, following the
   [guidelines](docs/guidelines.md).
4. Run `python -m unittest`.
5. Update the docs and `CHANGELOG.md` if behaviour changed.
6. Open a pull request and fill in the template.

## Commit messages

One short line saying what changes, in the form "Add…" or "Fix…". Explain why in
the body if it is not obvious.

## License

Contributions are accepted under the [MIT license](LICENSE).

By taking part you agree to the [code of conduct](CODE_OF_CONDUCT.md).
