# Pilot attempt 2

Compiler `gemma-claims-2`, reference `pilot-ref-2`, model `gemma4-e4b-8k`, live run.

Result: critical recall 15/19 = 79%. Under the 80% bar. NOT PASSED.
Supported claims were not judged for this attempt.

What changed from attempt 1, and what it did:

| Change | Effect seen |
|---|---|
| Prompt asks for the figure in the sentence | p11-1 recovered (35,465 MDQ now in the sentence). p12-1 still missed |
| Linker also asked when an earlier claim names the same figure, even if the model marked no change | 3 links made. 2 right (payment refused after approval, wire moved to Friday). 1 WRONG: a question about releasing 35,465 dth was linked as replacing the standing bidder-contact request, which would hide that request |
| Names that are addresses dropped, contract ids need a digit | Keys are cleaner: no more "chris germany enron com" or "IROQUOISCONTRACT" |

New misses, both from the model quoting badly, not from the changes above:

- p02-1: the quote was taken from the quoted text ("will you use my name?") and not from the reply ("Will do."). Dropped as `quoted_only`.
- p15-1: the quote shortened a table row ("Total $19,657.03" for "Total 5367 ... $19,657.03"). Dropped as `quote_not_found`.

What compiler `gemma-claims-3` does about it:

1. The wrong link is the costly kind of error, so the linker is again asked only when the model itself marks a change.
2. A quote that skips part of one line is found on that line, and the stored span is the real text.
3. When a quote is not found, the model is asked once more for those facts only.
