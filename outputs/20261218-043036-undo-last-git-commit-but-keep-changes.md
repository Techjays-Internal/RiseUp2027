# Undo last git commit but keep changes

**Short answer:** use `git reset` to move the branch back one commit. Your file changes stay in the working directory.

```
git reset --soft HEAD~1   # undo commit, keep changes STAGED
git reset HEAD~1          # undo commit, keep changes UNSTAGED (same as --mixed, the default)
```

**Which one to pick**
- `--soft` moves HEAD back and leaves both the index (staging area) and working tree unchanged. Your changes remain staged and ready to re-commit [1][2].
- `--mixed` is the default. It leaves the working directory unchanged but updates the index to match the new HEAD, so nothing is staged [1][2].
- `--hard` overwrites the working tree and index. It discards your changes, so avoid it here [1][2][3].

`HEAD~1` can also be written `HEAD^` or just `HEAD~`. The Git docs show this exact pattern, "Undo a commit and redo": `git reset --soft HEAD^`, edit files, then `git commit -a -c ORIG_HEAD` to reuse the old commit message [1]. Git saves the old tip in `ORIG_HEAD`, so you can get back to it right after the reset [1].

**Caveats**
- If the commit is already pushed and others have pulled it, resetting rewrites history. In that case use `git revert` instead (a general Git practice; the Atlassian reset page I read was truncated before covering this [3]).
- If you only want to fix the message or add a missing file, `git commit --amend` is simpler [1].
- I couldn't read the Stack Overflow pages because the site blocked access. The answer rests on the official docs plus two tutorials.

## Sources

1. [git-reset Documentation](https://git-scm.com/docs/git-reset)
2. [Difference between git reset --mixed, --soft, and --hard (GeeksforGeeks)](https://www.geeksforgeeks.org/git/whats-the-difference-between-git-reset-mixed-soft-and-hard/)
3. [Git Reset | Atlassian Git Tutorial](https://www.atlassian.com/git/tutorials/undoing-changes/git-reset)
