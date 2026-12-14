# Tabs or spaces? (unverified)

**Insufficient evidence for a sourced answer.** Every page fetch failed with a network error, so I have no verified sources to cite. What follows comes from search-result snippets and my general knowledge, not from pages I read.

**Short answer:** there is no objectively correct choice. Follow the project's existing convention. For a new project, spaces are the safer default. Tabs are a reasonable choice if you want each reader to set their own indent width.

- **Spaces:** a space is always one column wide, so code looks the same in every editor and on printouts. This was the main argument in the Stack Overflow and Software Engineering Stack Exchange search snippets.
- **Tabs:** the display width is configurable per reader, and they take fewer keystrokes. This is general knowledge.
- **Consistency matters most.** One snippet said being consistent matters more than the specific tab-stop value. Avoid mixing the two in one file, and enforce the choice with `.editorconfig` or a formatter.
- **Language conventions, from memory:** Python's PEP 8 prefers spaces. Go (gofmt) and Makefiles use tabs.

## Sources

_No reliable sources were found._
