---
name: branch-before-changes
description: Before changing any file in a git repo, first create a new working branch from the latest main so that main never gets edited directly. Use this whenever a task is about to edit, create, rename or delete tracked files (code, docs, config, tickets, skills), including small fixes and "just one line" changes. Do not use it for read-only work such as explaining code, running tests or answering questions.
---

# Branch before changing files

Work for each task lives on its own branch cut from main. That keeps main clean,
makes the change easy to review or throw away, and stops unrelated work from
getting mixed together. The branch has to exist before the first edit, because
moving edits onto a branch afterwards is where changes get lost or tangled.

## Steps

1. Look at the current state:
   ```
   git branch --show-current
   git status --short
   ```
2. If you are already on a branch you created earlier in this task, stay on it and
   skip to the edits. Any other branch, including main, means create a new one.
3. If the working tree has uncommitted changes you did not make for this task, stop
   and ask the user whether to carry them over, stash them, or commit them first.
   Never stash, discard, or commit someone else's changes on your own.
4. Refresh main (skip if there is no remote or you are offline, and say so):
   ```
   git fetch origin main
   ```
5. Create and switch to the branch from the fresh main:
   ```
   git switch -c <type>/<short-slug> --no-track origin/main
   ```
   Use `main` instead of `origin/main` if there is no remote. `--no-track` matters:
   without it the new branch tracks origin/main, and a later push could aim at main.
6. Confirm with `git branch --show-current`, tell the user the branch name and the
   commit it is based on, then make the edits.

## Naming

`<type>/<short-slug>` in lowercase kebab-case, under about 40 characters.
- type is one of `feat`, `fix`, `docs`, `chore`, `test`, `refactor`
- add the ticket number when there is one, for example `feat/005-date-filter`
- example: `fix/hot-water-label`

## Gotchas

- Never commit, push, or force-push to main. If you notice you are on main with
  edits already made, say so and move them to a branch before going further.
- Do not create a branch for read-only work. Wait until a change is actually needed.
- One branch per task. A second, unrelated task gets its own branch from main, not
  a continuation of the first.
- Do not push the branch, open a pull request, or delete other branches unless the
  user asks.
- If the branch name already exists, pick a different slug rather than reusing or
  resetting the old branch.

## Version

0.1.0
