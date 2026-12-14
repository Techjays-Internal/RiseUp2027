# Undo last git commit but keep changes

## Short answer

Use `git reset` to move the branch back one commit. Your files stay as they are.

- **Keep changes staged:** `git reset --soft HEAD~1`
- **Keep changes in the working directory, unstaged:** `git reset HEAD~1`, which is the same as `git reset --mixed HEAD~1`

## Details

- `--soft` leaves the working tree files and the index unchanged [1]. GeeksforGeeks describes it as undoing the commit while keeping the changes staged, ready to recommit [2].
- `--mixed` is the default mode. It leaves the working directory unchanged and updates the index to match the new HEAD, so nothing is staged [1][2]. If you want the changes in your working directory but not staged, this is the one to use.
- `HEAD~1` (or `HEAD^`) means the commit before the current one [2].
- Don't use `--hard`. It resets the index and working directory too, so pending work is lost [3].
- Git saves the old tip as `ORIG_HEAD` before a reset [1]. To redo the commit with its original message, run `git commit -c ORIG_HEAD`. The Git documentation shows this "undo a commit and redo" workflow, using `git reset --soft HEAD^` [1].
- If you've already pushed the commit, resetting rewrites history. `git revert HEAD` is the safer choice there, because it adds a new commit that undoes the change [2].
- If you only want to fix the message or add a file, `git commit --amend` is simpler [2].

## Caveats

I couldn't open the Stack Overflow answers because the site returned a 403. The claims above come from the Git documentation, Atlassian and GeeksforGeeks. The advice about pushed commits comes only from GeeksforGeeks [2].

## Sources

1. [git-reset documentation](https://git-scm.com/docs/git-reset)
2. [How to Undo Last Commit in Git? - GeeksforGeeks](https://www.geeksforgeeks.org/git/how-to-undo-last-commit-in-git/)
3. [Git Reset | Atlassian Git Tutorial](https://www.atlassian.com/git/tutorials/undoing-changes/git-reset)
