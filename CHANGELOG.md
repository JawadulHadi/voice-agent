# Changelog

Format based on [Keep a Changelog](https://keepachangelog.com/).

## [0.1.0] - not yet released

### Added

- Listening by microphone or typing, written as tasks, meetings, shopping lists,
  payments, decisions, questions and notes
- Evidence for every line, visible doubts, spoken corrections and removals
- Saving only after a read-back and a yes, with copy and download
- `run.py`, `start.bat` and a VS Code launch setting: no installation needed
- Documentation, licence, issue and pull request templates
- Tests on Windows and Linux

### Fixed

- Large amounts such as "$2 million" were written as "2 USD"
- Running the tests with `python -m unittest`, or a test file directly, now works
- A new sentence containing "okay", "sure", "right" or "correct" no longer saves
  the note after a read-back
- "sorry" or "actually" no longer changes a line unless only a new value follows
- "no wait, make it 4" is kept as one correction
- Two different days in one line leave the date empty instead of picking one
- "by 2030" is no longer read as a time, and "a hundred and five dollars" is no
  longer read as 5
- "the 31st" and "February 29" find the next month or year that has that day
- "Dr.", "Mr." and "rs." no longer cut a line in two
- A written date is no longer saved as a phone number
- The microphone no longer turns itself back on while the app is speaking or
  after you stop it
- A refused request now always gets its reply on Windows
