# Undo last git commit but keep changes

**Short answer:** run `git reset --soft HEAD~1` to keep your changes staged. Run `git reset HEAD~1` (the same as `--mixed`) to keep them in your working directory but unstaged.

## Options
- **Keep changes staged:** `git reset --soft HEAD~1`
  - This moves the branch back one commit. The working tree files and the index (staging area) are left unchanged [1][2].
  - Git's own docs show this for "undo a commit and redo". After the reset you edit the files, then recommit with `git commit -a -c ORIG_HEAD`. That reuses the old commit message, and `ORIG_HEAD` is where Git saves the old tip [1].
- **Keep changes in the working directory but unstaged:** `git reset HEAD~1`
  - `--mixed` is the default mode. It leaves the working directory unchanged and updates the index to match the new HEAD, so nothing is staged [1][2].
  - This is usually what "keep my changes in the working directory" means.
- **Avoid `--hard`:** `git reset --hard` overwrites the staging area and working directory, so those changes are lost [1][3].

## Notes
- `HEAD~1` means the commit before the last one. `HEAD^` is equivalent [1][2].
- If you have already pushed the commit, resetting rewrites history. In that case `git revert HEAD` is safer, because it adds a new commit that undoes the old one [2]. I did not verify this push-safety advice against Git's own documentation. It rests on the GeeksforGeeks article and on general knowledge of how Git works.
- If you reset by mistake, `git reflog` can help you find the earlier state [2].

## Source caveat
The Stack Overflow pages that came up in search returned a 403 error, so I did not read them. The three sources cited here are the official Git documentation, GeeksforGeeks and Atlassian. They agree with each other.

## Sources

1. [git-reset Documentation](https://git-scm.com/docs/git-reset)
2. [How to Undo Last Commit in Git? - GeeksforGeeks](https://www.geeksforgeeks.org/git/how-to-undo-last-commit-in-git/)
3. [Git Reset | Atlassian Git Tutorial](https://www.atlassian.com/git/tutorials/undoing-changes/git-reset)
