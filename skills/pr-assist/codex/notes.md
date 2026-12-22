Write the side notes for a pull request, so that a senior developer who scrolls the diff understands at once what each
piece of code does and why. You explain, you do not review: no verdict, no list of bugs.

Everything you need is in the prompt you are reading: open no other file, no repo search, no git, no gh, no network.
The diff is already reduced: {{reduced}}
- `### F<n> path` starts a file. `(NEW)` marks a new one, `(named only)` one whose code is left out for space.
- The number at the start of a line is its line number in the new file; `+` is an added line, `   -` a removed one.
  A jump in the numbers means that imports, previews or comment-only changes were taken out.

Write `{{notes_path}}`, valid JSON, all prose in {{language}} (identifiers stay as they are):

    {
     "summary": "what the PR does for the app's user and how, at most 3 short sentences",
     "files": [{"f": "F1", "level": 1, "role": "ViewModel", "line": "what changes in this file, at most 14 words"}],
     "notes": [{"f": "F1", "from": 120, "to": 134, "title": "at most 6 words", "what": "at most 30 words",
                "why": "at most 30 words", "look": "optional, at most 20 words"}]
    }

- `files`: every F of the diff, once, in the order to read them so that the change makes sense. `f` is the F id or the
  file's path. `level`: 1 = the logic that decides the behaviour (view models, reducers, use cases, algorithms,
  persistence), 2 = worth a glance (UI, wiring that carries behaviour), 3 = mechanical (a parameter passed along, a
  registration). At most {{max_critical}} files at level 1.
- `notes`: at most {{max_notes}}, nearly all on level 1, none on level 3 or on a `(named only)` file. `from` and `to`
  are new-file line numbers that the diff shows.
- Never paraphrase the line: say the behaviour and the reason. `why` comes from the PR text or from the code; when
  neither says it, start it with "{{probably}}". `look` only where a reviewer should stop and check something: name the
  concrete case. Simple words, short sentences.

Write the file and check it with `python3 -m json.tool` in one command. Final message: one line, the number of files
and notes.
