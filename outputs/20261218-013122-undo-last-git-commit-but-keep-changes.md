# Undo last git commit but keep changes

**Short answer:** run one of these:

```
git reset --soft HEAD~1   # undo the commit; changes stay STAGED
git reset HEAD~1          # same as --mixed: undo the commit; changes stay in files, UNSTAGED
```

**Details**
- `git reset` moves HEAD (and the current branch) to another commit. It can undo commit, merge, rebase and pull. The default mode is `--mixed` [1][4].
- `--soft` leaves the working tree and the index unchanged, so the undone commit's changes remain staged and ready to recommit [1][2][3]. The Git docs show this as "undo a commit and redo": `git reset --soft HEAD^`, edit, then `git commit -a -c ORIG_HEAD` to reuse the old message [1].
- `--mixed` leaves the working directory unchanged but updates the index, so the changes stay in your files but are unstaged. Use it if you want to review the changes before recommitting [1][2][3].
- Don't use `--hard`. It discards staged and working-directory changes [1][2][4].
- If you only want to fix the message or add a file, use `git commit --amend` [3].
- If the commit is already pushed and shared, use `git revert HEAD`. It adds a new commit that undoes the old one and doesn't rewrite history [3].
- `git reflog` can help you recover a previous state if you reset by mistake [3].

**Notes on sources:** The Stack Overflow pages returned HTTP 403, so I didn't read them. The advice about avoiding history rewrites on shared branches is standard practice. Source [3] supports the `revert` option, but none of the pages I read spelled out the shared-branch warning in detail. The Atlassian page was truncated before its sections on `--soft` and `--mixed`. I used it only for the point that `--mixed` and `HEAD` are the defaults and for its `--hard` warning.

## Sources

1. [git-reset Documentation (git-scm.com)](https://git-scm.com/docs/git-reset)
2. [GeeksforGeeks: git reset --mixed, --soft, --hard](https://www.geeksforgeeks.org/git/whats-the-difference-between-git-reset-mixed-soft-and-hard/)
3. [GeeksforGeeks: How to Undo Last Commit in Git](https://www.geeksforgeeks.org/git/how-to-undo-last-commit-in-git/)
4. [Atlassian: Git reset](https://www.atlassian.com/git/tutorials/undoing-changes/git-reset)
