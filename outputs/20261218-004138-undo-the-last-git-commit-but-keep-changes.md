# Undo the last git commit but keep changes

## Short answer

```
git reset --soft HEAD~1   # undo commit, changes stay STAGED
git reset HEAD~1          # undo commit, changes stay in working dir, UNSTAGED (--mixed is the default)
```

Both commands move the branch back one commit. They don't touch your files. `HEAD~1` (or `HEAD^`) means the commit before the latest one [2].

## Details

- **`--soft`** moves HEAD only. It leaves your working tree files and the index (staging area) unchanged. The changes from the undone commit therefore show up as staged, ready to re-commit [1][2].
- **`--mixed`** is the default when you give no flag. It leaves the working directory unchanged but resets the index to match the new HEAD, so nothing is staged [1][2][3]. Choose this if you want to review the changes or re-stage them selectively.
- **Avoid `--hard`.** It overwrites working tree files and discards your changes [1][3].
- **Fixing the commit message or contents.** The git docs give an "undo a commit and redo" recipe: `git reset --soft HEAD^`, edit the files, then `git commit -a -c ORIG_HEAD`. That reuses the old commit message. `git commit --amend` is another option [1][2].
- **Already pushed?** Reset rewrites history, so don't use it on a shared branch. `git revert HEAD` instead adds a new commit that undoes the change [2][3].
- **Recovery.** Git sets `ORIG_HEAD` to the old tip before a reset. The reflog also records it, so `git reset ORIG_HEAD` or `git reflog` can get the commit back [1][3].

## Caveats
I couldn't open the Stack Overflow pages because they returned HTTP 403. The sources I did read agree with each other. [3] is a tutorial-style page and [2] is a general tutorial. The official git documentation is [1].

## Sources

1. [git-reset Documentation](https://git-scm.com/docs/git-reset)
2. [How to Undo Last Commit in Git? - GeeksforGeeks](https://www.geeksforgeeks.org/git/how-to-undo-last-commit-in-git/)
3. [Reset modes explained — runbook.academy](https://runbook.academy/courses/git-cicd-gitops/lessons/git-cicd-gitops-xv-01-reset-modes-explained/)
