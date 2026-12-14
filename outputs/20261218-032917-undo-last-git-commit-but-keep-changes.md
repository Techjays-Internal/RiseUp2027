# Undo last git commit but keep changes

**Caveat:** I couldn't open any pages. Every fetch failed with a network error. This answer rests on search-result snippets from git-scm.com, Stack Overflow and GeeksforGeeks, plus general git knowledge. I did not verify it against the full pages, so there are no formal citations.

## Answer

Run one of these:

```
git reset --soft HEAD~1   # undo the commit; changes stay STAGED
git reset HEAD~1          # undo the commit; changes stay in the working directory, UNSTAGED (--mixed is the default)
```

- `HEAD~1` means the commit before the latest one. The snippets describe it as pointing the branch at the parent commit.
- `--soft` moves only the branch pointer. Your index and working directory still contain your changes, so you can recommit right away. The Stack Overflow and GeeksforGeeks snippets both say this.
- With no flag, `--mixed` is the default (per the git-scm docs snippet). It also resets the staging area, so your files keep their changes but they are unstaged. This is the right choice if you want the changes only in the working directory.
- Don't use `--hard`. It discards the changes.

## Caution
- If you have already pushed the commit, resetting rewrites history. You would then need a force-push, which can disrupt collaborators. Consider `git revert HEAD` for shared branches. This is general git knowledge and I did not verify it in this session.
- If you reset by mistake, `git reflog` can usually recover the old commit. This is also from general knowledge, not from the pages I tried to read.

## Sources

_No reliable sources were found._
