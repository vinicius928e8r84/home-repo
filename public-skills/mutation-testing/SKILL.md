---
name: mutation-testing
description: Mutation testing limited to the lines you just changed, in any language. Use when asked to run mutation tests, kill surviving mutants, or check whether the tests would catch a bug in a commit, a branch or uncommitted work, or when a repo's checks call for it before a change is reported as done.
---

# Mutation testing on changed lines

A mutation tool breaks the code in small ways (each break is a **mutant**) and runs the tests against each one. A mutant that no test notices **survived**: the tests would miss that bug too.

The result is **information, never a gate**. Survivors don't block a commit, a merge or CI, so add no hook, CI step or failing threshold. A target such as 85-90% killed is a hint about where to look. Finish the work and report what you found, whatever the score.

If the repo has notes on this (often `docs/mutation-testing.md`), read them first; their commands win.

## 1. Find the changed lines

Pick the base. The diff runs from it to the working tree, so uncommitted edits are always included.

| What changed | `BASE` |
|---|---|
| Uncommitted work | `HEAD` |
| The last commit | `HEAD~1` |
| The whole branch | `$(git merge-base origin/main HEAD)`, or whatever the main branch is called |

If the user didn't say, use the whole branch when you are not on the main one, else uncommitted work, else the last commit. If your shell forgets variables between calls, set `BASE` in every command: with an empty base, some tools silently mutate the whole project.

List the ranges, with your source paths after `--` (no tests, no lockfiles):

```sh
git -c core.quotePath=false diff -U0 --no-ext-diff --no-color --relative --diff-filter=d --dst-prefix=b/ "$BASE" -- src |
  awk '/^\+\+\+ /{f=""} /^\+\+\+ b\//{f=substr($0,7); sub(/\t$/,"",f)} /^@@/{if(f==""){print "unreadable path before " $0 >"/dev/stderr"; exit 1} split(substr($3,2),a,","); n=(a[2]==""?1:a[2]); if(n>0) print f":"a[1]"-"a[1]+n-1}'
git ls-files --others --exclude-standard -- src
```

The first command prints `file:start-end`. If it stops with `unreadable path`, read the ranges of that file by hand. The second lists untracked files, where every line counts as changed. No ranges and no new files means there is nothing to mutate: say so and stop.

## 2. Run the tool on those lines only

Run the tests first. If they fail, fix that before anything else: mutation results on a red suite mean nothing.

Use the tool the repo already has. Otherwise install the one below as a dev dependency and tell the user you added it. Flags change between versions, so the installed `--help` wins over this table.

| Language | Tool | Narrowest scope | Command |
|---|---|---|---|
| JS, TS | StrykerJS, plus `@stryker-mutator/<runner>-runner` | line | `npx stryker run --testRunner vitest --mutate "src/a.js:13-26,src/b.js:4-9" --reporters clear-text` |
| Go | Gremlins | line | `gremlins unleash --diff "$BASE" --output-diff-statuses l` |
| Rust | cargo-mutants | line | `d=$(mktemp) && git diff "$BASE" > "$d" && cargo mutants --in-diff "$d"; rm -f "$d"` |
| PHP | Infection | line | `vendor/bin/infection --git-diff-lines --git-diff-base="$BASE"` |
| Python | mutmut 3 | function | `mutmut run "pkg.module.*my_func__mutmut_*"` |
| Python | Cosmic Ray, with `cr-filter-git` | line, slower | set `branch` under `[cosmic-ray.filters.git-filter]`, then `init`, filter, `exec` |
| Java, Kotlin | PIT | class | `mvn test-compile org.pitest:pitest-maven:mutationCoverage -DtargetClasses='com.acme.Foo*' -DoutputFormats=XML` |
| C# | Stryker.NET | file | `dotnet stryker --since:$(git rev-parse "$BASE")` |
| Ruby | mutant | method | `bundle exec mutant run --since "$BASE"` (paid for closed source) |
| C, C++ | Mull | line | `gitDiffRef` and `gitProjectRoot` in `mull.yml` |

**When the tool only takes a file, class or function**, run it on the smallest unit that contains the change, then discard every mutant whose line is outside your ranges. Those are old code, not this task.

What the tools don't tell you:
- **StrykerJS** only creates a mutant that fits entirely inside the range. If you changed one line of a multi-line expression, widen the range to the whole statement.
- **mutmut** skips code outside functions. `mutmut results` lists what wasn't killed ("not checked" means you didn't ask for it), `mutmut show <name>` prints the diff. Its `@@` line numbers count from the top of the function, so match the `-` line to your ranges.
- **Cosmic Ray** edits your source files in place while it runs. Don't touch them until it ends.
- **cargo-mutants, Cosmic Ray and Infection** read `git diff`, so run `git add -N <file>` on new files first.
- **Stryker.NET** accepts a branch, a tag or a full commit hash, but not `HEAD` or a short hash.
- **PIT** writes `target/pit-reports/mutations.xml`: filter it by `lineNumber`. JUnit 5 needs `pitest-junit5-plugin`.
- Some tools exit non-zero when mutants survive. That is a result, not a failed run.

**No tool for the language, or the change is somewhere the tool skips:** mutate by hand. Break one changed line at a time (flip a comparison, move a boundary by one, drop a call, return a constant), run the tests that cover it, and undo that same edit. Don't undo with `git checkout`, which would also erase uncommitted work.

## 3. Read the report

Sort every mutant on the changed lines:

| Result | Also called | What to do |
|---|---|---|
| **Killed** | caught | Nothing. A test noticed. |
| **Survived** | lived, missed | The tests still passed. Ask the question below. cargo-mutants says `MISSED` without telling you if any test ran the line, so check that first. |
| **No coverage** | not covered, no tests | No test runs the line, which is the bigger gap. Go to step 4. |
| **Timed out** | timeout | Usually an endless loop, which counts as caught. If it doesn't look like one, run it again alone. |
| **Invalid** | unviable, not viable, compile error, skipped | It didn't build, or it is outside the change. Ignore it. |

For each survivor, ask: **what input makes the mutant give the user a different result?**

- **You can name one:** a test is missing. Go to step 4.
- **There is none:** the mutant is **equivalent**. Write the reason and no test. In `if (price < best) best = price`, changing `<` to `<=` only assigns an equal value again.
- **There is one, but nobody would care** (the wording of a debug log, a cache size): leave it, and say why.

Don't call a mutant equivalent because its test is hard to write. The reason must hold for every input the code can receive.

## 4. Write the missing test, then watch the mutant die

For each survivor or uncovered line that matters:

1. Write a test for the **behaviour**, through the public interface, with the input you named. Name it after the rule ("an order of exactly 50 ships free"), not after the mutant. One good test often kills several mutants.
2. Take the expected value from what the code is **supposed** to do (the spec, the docs, the task), not from what it returns today.
3. Run it on the real code. If it fails, you may have found a real bug: tell the user, and don't bend the test to make it pass.
4. Run the mutation tool again on the same lines and check that this mutant is now killed. If it survived, the test doesn't check what you thought. Lines that had no coverage can show new survivors now: take those back to step 3.

Change tests, not production code, to kill a mutant. Don't assert on private details, and don't turn mutants off in config to raise the score.

You are done when every mutant on the changed lines is killed, equivalent with a reason, or left alone with a reason.

## 5. Report

Run the full test suite once more. Remove what the tool left behind (`reports/`, `.stryker-tmp/`, `mutants/`, `mutants.out/`) or ignore it in git. Then tell the user, briefly:

- the lines you checked, and the counts before and after;
- each mutant you killed: what the tool changed, and the test that now catches it;
- each one you left: what the tool changed, and why it is equivalent or not worth a test, plus any real bug you found.

## Making it a habit in a repo

Only when the user asks. Keep `AGENTS.md` (or `CLAUDE.md`) short, because it is read every time, and point to a file with the details:
```md
## Verification Checks
Before you say something is done, run the tests, then the mutation tests on the lines you changed.
How: docs/mutation-testing.md. A surviving mutant blocks nothing; it shows which test to improve.
```

In `docs/mutation-testing.md`, write the exact command for this repo, anything specific to it, and a "Findings" list where each run adds a line: date, what was checked, what survived and why.
