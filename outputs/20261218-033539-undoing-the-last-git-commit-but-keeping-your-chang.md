# Undoing the last git commit but keeping your changes

**Short answer:** run

```
git reset HEAD~1
```

This removes the last commit and leaves your edited files in the working directory. Because `--mixed` is the default mode, it is the same as `git reset --mixed HEAD~1`. Your changes end up unstaged. To keep them staged instead, use `git reset --soft HEAD~1`.

**Why this works**

- The official git docs say `git reset [<mode>] <commit>` moves which commit HEAD points to, and that `--mixed` is the default mode. In `--mixed`, the working directory is left unchanged and the index is updated to match the new HEAD, so nothing is staged [1].
- `--soft` leaves the working tree files and the index unchanged, so your changes stay staged and you can commit them again right away [1][2].
- `HEAD~1` means the commit before HEAD, i.e. the last commit [3].

**Choosing a mode**

| Command | Commit removed | Changes in working dir | Changes staged? |
|---|---|---|---|
| `git reset --soft HEAD~1` | Yes | Kept | Kept staged |
| `git reset HEAD~1` (`--mixed`) | Yes | Kept | Unstaged |
| `git reset --hard HEAD~1` | Yes | **Discarded** | Discarded |

Avoid `--hard` for this purpose, since it deletes the changes [2].

**Then:** edit or re-add files as needed, and run `git commit` again. Use `git commit -c ORIG_HEAD` to reuse the old message. Git sets `ORIG_HEAD` to the previous branch tip during reset [1].

**Caution:** If the commit has already been pushed to a shared branch, rewriting it with reset will cause problems for others. In that case, `git revert HEAD` adds a new commit that undoes it instead. This is general git practice; I did not verify it against a cited source.

**Source note:** The main sources agree. I could not open the Stack Overflow answers on this topic because they blocked automated access, so I relied on the sources listed below.

## Sources

1. [Git - git-reset Documentation (git-scm.com)](https://git-scm.com/docs/git-reset)
2. [What's The Difference Between git reset --mixed, --soft, and --hard? (GeeksforGeeks)](https://www.geeksforgeeks.org/git/whats-the-difference-between-git-reset-mixed-soft-and-hard/)
3. [How do I undo the last commit without losing changes? (GitHub Community Discussion #169763)](https://github.com/orgs/community/discussions/169763)
