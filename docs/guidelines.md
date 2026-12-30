# Guidelines

## Product

1. **Never guess.** Leave a detail out, or mark it, when it could mean two things.
2. **Show the evidence.** Every written detail traces back to words that were said.
3. **Ask before keeping.** Nothing is stored without a clear yes.
4. **Keep the speaker's words.** No rephrasing and no summarising.
5. **A wrong line is worse than a missing one.**

## Code

- Python 3.10+ standard library only. A new dependency needs a written reason.
- `listening/` stays free of web and database code.
- Treat everything said or received as untrusted. The page sets text with
  `textContent`, never as HTML.
- Prefer a small, readable rule to one large pattern. Say why a rule exists when
  it is not obvious.
- A new pattern must stay fast on long junk input.
- Every behaviour change comes with a test.

## Security and privacy

- The server stays on `127.0.0.1` unless it first gets authentication.
- No inline script or style; the security policy forbids them.
- Do not log what people say.
- No analytics or outside requests.

## Writing

- Plain English, short sentences, the words a user would use.
- State limits where a reader would otherwise assume more.
- Claim "tested" only for what was actually run.
