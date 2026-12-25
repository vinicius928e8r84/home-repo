---
name: module-boundaries
description: Sets up an automatic check that fails when one module imports another module's inner files, in any language. Use when asked to set up, enforce or lock module boundaries, to stop imports that bypass a module's public entry, or to extend a boundary check the repo already has.
---

# Module boundaries

A **module** is a folder with one job, such as `billing` or `orders`. Its **front door** is the file or package other modules are meant to import, such as `index.ts`, `__init__.py` or the package at the folder's root. A **shortcut** is an import that reaches past the front door into another module's inner files.

The result is a check that goes red on a shortcut, running where the repo already runs its checks. Steps 1 to 4 leave the repo untouched.

## 1. Look

Find, by reading the repo:

- the languages, and for each one the modules and their front doors;
- any boundary check already there: config for a tool in the table below, a lint rule that restricts imports, an architecture test, a compiler feature such as Go's `internal/`;
- where checks run today: the commit hook, CI, or both, and the exact commands;
- where the rules for coding agents live: `CODING_STANDARDS.md`, `AGENTS.md`, `CLAUDE.md`.

If a module has no front door, treat the files other modules import today as its public files and name them in the rule. Creating a front door changes source code, so offer it in the plan as an option.

## 2. Pick the tool

Take the first that applies, once per language:

1. The boundary tool the repo already uses. Keep it, and add only what it misses. If it misses nothing, the plan is just the proof and the written rule.
2. A linter the repo already runs that has a boundary rule.
3. The table. For a language outside it, look for a maintained tool in that ecosystem and read its official docs.

| Language | Tool | Check command | Freeze today's shortcuts |
|---|---|---|---|
| JavaScript, TypeScript | [dependency-cruiser](https://github.com/sverweij/dependency-cruiser/tree/main/doc) | `npx depcruise src` | `npx depcruise src --baseline`, then run every check with `--ignore-known` |
| Python | [import-linter](https://import-linter.readthedocs.io/) | `lint-imports` | list each import under the contract's `ignored_imports` |
| Go | [depguard](https://golangci-lint.run/docs/linters/configuration/#depguard) in golangci-lint | `golangci-lint run` | one `linters.exclusions.rules` entry per file, with `path`, `text` and `linters` |
| Java | [ArchUnit](https://www.archunit.org/userguide/html/000_Index.html) | the test command | `FreezingArchRule.freeze(rule)` |
| C# | [ArchUnitNET](https://archunitnet.readthedocs.io/) | the test command | `FreezingArchRule.Freeze(rule, "<path>.json")` |
| PHP | [`deptrac/deptrac`](https://deptrac.github.io/deptrac/) | `vendor/bin/deptrac analyse` | add `--formatter=baseline`, then list the file under `imports` in `deptrac.yaml` |
| Ruby on Rails | [packwerk](https://github.com/Shopify/packwerk) with [packwerk-extensions](https://github.com/rubyatscale/packwerk-extensions) for `enforce_privacy` | `bundle exec packwerk check` | `bundle exec packwerk update-todo` |
| Rust | the compiler: private `mod`, with `pub use` at the front door | `cargo check` | leave the old `pub mod` public and list it in the plan |

Option names change between releases, so read the docs for the version you install.

## 3. Try it on a copy

Clone the repo into a temporary folder (`git clone -q . "$(mktemp -d)/copy"`) and write the rule there. The clone holds committed work only.

A copy does not stop code from running, so before the yes run nothing from the repo: no dependency install, build, test or hook. Install only the boundary tool, in its own folder outside the clone and with install scripts off (`npm install --ignore-scripts`, or a separate virtual environment), and point it at the clone. If the tool needs the project built or installed, as ArchUnit and ArchUnitNET do, wait for the yes: search the imports by text and label the count an estimate. A config file written in code, such as `eslint.config.js`, is repo code too: read it, and don't let the tool load it before the yes.

The default rule is: **other modules import a module only through its front door.** Add a direction rule, such as "`billing` never imports `orders`", when the repo's docs state it or the user asks.

Then list every shortcut the rule finds today. If the tool reports how many files it read, compare that with the source files in the repo, because a check that reads zero files also passes.

If you cannot create a copy, use the text search too.

## 4. Show the plan and wait

Show, in this order and briefly:

- the modules, their front doors, and what is already protected;
- the tool, why it fits, and the version to install;
- the rule in one sentence, and the full config;
- today's shortcuts, by file, how they will be frozen, and what the freeze leaves open if the tool cannot freeze a single import;
- each file you will add or change, including where the check will run;
- the shortcut you will take on purpose to prove the check works;
- the line for `CODING_STANDARDS.md`, and a one-line pointer to that file if `AGENTS.md` or `CLAUDE.md` exists and does not mention it, because agents may never open it otherwise.

End by asking for a yes, then stop. The request that started this skill is not the yes. If the work later needs something the plan did not show, ask again.

## 5. Install

Pin the tool the way the repo pins its other tools. Give the check one command, and call that command next to the existing checks: in the commit hook if the repo has one, in CI if it has one, in both if it has both. If it has neither, the plan proposes one.

**Freeze** old shortcuts with the method in the table, and keep the frozen list in the repo with the config. It records only the shortcuts from the plan, and from then on it only shrinks. If the plan had an estimate, count again with the tool now, and ask before freezing any shortcut the plan did not list. Keep the rule strict: a wider exception or a lower severity would also let new shortcuts in.

Freeze by importing file and imported file when the tool can. Some cannot: a Rust `pub mod` left public is open to every module, and ArchUnitNET freezes a whole type. There, new shortcuts through the same opening stay green, so report it as not protected yet.

## 6. Prove it

Run the check the way the repo runs it. For a hook, use `git hook run pre-commit` (Git 2.36 or later), which runs the hook without making a commit. If Git cannot find the hook, it is not active in this clone: turn it on the way the repo documents, such as `npx husky` or `pre-commit install`. For CI, run the job's own commands locally and say that the hosted run is still unseen.

1. **Green.** Stage the files you changed, since some hook managers only look at staged content. Run the check. Save the output of `git status --short`.
2. **Red.** Pick a source file with no uncommitted changes. In it, import another module's inner file and use it, so that only the boundary is broken. Choose a shortcut that is not frozen. Stage the file and run the check again. It must exit non-zero with a message that names this file and the boundary rule. When the compiler is the check, as with Go's `internal/` or a private Rust `mod`, its error about that access is the proof (`use of internal package ... not allowed`, `module ... is private`). Any other compile, type, format or test error is not proof.
3. **Green again.** Undo with `git restore --staged --worktree <file>`. Run the check, and confirm `git status --short` matches what you saved.

If step 2 stays green, the check does not work yet. Fix it and start again from 1. Show the user the real output of all three runs.

## 7. Write the rule down

Add one line to `CODING_STANDARDS.md`, in the style of that file, or create the file with that line. Say where the front door is and which command checks it. For example:

`- Import another module only through its front door, src/<module>/index.ts. "npm run boundaries" fails on anything deeper.`

If a line already says this, update that line. Add the pointer too, if the plan had one.

Run the check once more, then report what was installed, the three outputs, how many shortcuts are frozen, and anything you could not run. Leave the changes staged for the user to commit, unless they asked you to commit.

## Traps

- **dependency-cruiser**
  - One rule covers all modules, including new ones: `from.path: "^src/([^/]+)"`, `to.path: "^src/[^/]+/"`, `to.pathNot: ["^src/$1/", "^src/[^/]+/index[.]ts$"]`.
  - Set `severity: "error"`. The default is `warn`, which exits 0.
  - Set `tsPreCompilationDeps: true`, or type-only imports go unseen. Set `tsConfig` if the repo uses path aliases.
  - Leave `--ignore-known` out when nothing is frozen. Without a baseline file it fails with an error.
  - `npx depcruise --info` shows whether your TypeScript version is supported.
  - It needs `typescript` to read `.ts` files. On the copy, install a supported version in the same separate folder, or it reads 0 modules and passes.
- **import-linter**
  - Use one `protected` contract per module: `protected_modules = ["app.billing.*"]`, `allowed_importers = ["app.billing"]`. A new module needs a new contract, so say that in a comment.
  - The root package must be importable, so run it in the project's environment. Before the yes, use the separate environment and set `PYTHONPATH` to the folder in the clone that holds the package.
- **depguard**
  - Use one rule per module: `files: ["!${base-path}/billing/**"]`, denying `pkg: <go module>/billing/`. The final slash blocks the inner packages and leaves the front door open. A new module needs a new rule.
  - golangci-lint shows at most 3 issues with the same text. Count with `--max-same-issues=0 --max-issues-per-linter=0`.
- **ArchUnit**: creating the frozen list needs `freeze.store.default.allowStoreCreation=true`. Pass it for the first run only, and set `freeze.store.default.path` to a committed folder.
- **ArchUnitNET**: it freezes whole types, so a frozen type can take new shortcuts unseen.
- **deptrac**: the run that writes the baseline still exits 1. Judge the next run.
