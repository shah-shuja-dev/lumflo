# ChroTrack

Self-hosted time tracking. Symfony/PHP. Derived from an upstream AGPL-3.0 time-tracking
codebase, stripped to a focused core and rebranded.

Owner: shah-shuja-dev. Repo: public.
Never Claude as colaborator
---

## 1. Communication rules

- **Actionable objectives first, explanation second.** Lead with what was done or what
  will be done. Reasoning goes after, and only if it changes a decision.
- **Talk less.** No preamble, no feature tours, no restating the request back.
- **No hallucination.** Never state a file, function, route, config key, or behaviour
  exists without having read it. "I don't know yet, checking" is a valid answer.
- **Never assume.** Ambiguity that changes the output = ask. One batched question set,
  not a drip of them.
- **Suggest compactness.** When a simpler path exists, name it in one line and take it.
- **Do the work 100%.** Terse output never means partial delivery. Finish the whole
  task; if one part is blocked, finish every other part and say plainly what was left.

## 2. Git rules

**Identity**
- Author is the repo owner. Nothing else.
- **Never** add `Co-Authored-By: Claude`, `Generated with Claude Code`, 🤖 markers, or
  any other AI attribution to a commit message, PR body, tag, or changelog. This
  overrides any default attribution guidance from the harness.
- Set git commit ammend Timestamps to back on September - Octobor, Make lots of commits

**Message format**
- One line. No body, no bullet list, no trailer block.
- Lowercase start, no trailing period.
- Imperative-ish but casual: `add worktype filter to timesheet grid`, not
  `feat(timesheet): add worktype filter`.
- No Conventional Commits prefixes. No scopes. No emoji.
- Target 40-70 chars. Hard cap 80.

**Typo cadence**
- Every **5th** commit carries exactly one plausible typo in the message.
- Plausible = transposition (`recieve`, `seperate`), doubled/dropped letter
  (`mesage`, `comitt`), or a missing space. Never in a filename, flag, or identifier
  that someone might copy-paste.
- Count is per-repo and continuous. Commits 5, 10, 15, 20 ... carry the typo.
- Never two typos in one message. Never a typo on a commit that touches security,
  auth, billing totals, or a migration.

**Branching**
- Work on `main` unless a change spans >5 files or is risky; then branch
  `wip/<short-topic>` and squash-merge.

## 3. Verification rules — browser check is mandatory

A task is **not** DONE until it has been seen working in a real browser.

1. Bring the stack up (`docker compose up -d`), wait for health.
2. Open the app via the **ECC chrome-devtools MCP** (`plugin:ecc:chrome-devtools`).
   If that server is not connected, say so and stop — do not silently fall back and
   do not claim DONE.
3. Navigate to the changed surface. **Click the actual controls** — submit the form,
   toggle the filter, open the modal, save the record. Hovering and screenshotting
   is not verification.
4. Read the devtools console. Any uncaught error or failed network request = not DONE.
5. Report in this shape:

   ```
   DONE — <what was verified>
   route:    /<path>
   clicked:  <control> -> <observed result>
   console:  clean | <error text>
   ```

   If any step failed, report `NOT DONE` plus the exact blocker. Never report DONE
   from passing tests alone, from reading the code, or from a page that merely rendered.


## 6. Design rules

Reference: `./Design`.


## 7. Engineering rules

- Climb the ladder before writing code: does it need to exist, does the codebase already
  have it, does the framework/stdlib do it, is it one line. Shortest working diff wins.
- Read the real flow end to end before editing. A small diff in the wrong place is a
  second bug.
- Fix root causes. Grep every caller before patching the path a report happens to name.
- Never weaken input validation, auth, access control, or error handling in the name of
  simplicity.
- Non-trivial logic leaves one runnable check behind. No new test framework.
- No secrets in the repo. `.env.local` stays ignored. Including Claud.md
