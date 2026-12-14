# Pilot attempt 3

Compiler `gemma-claims-3`, reference `pilot-ref-2`, model `gemma4-e4b-8k`, live run.

Result: critical recall 16/19 = 84%, references 52/52, leaks 0.
Supported claims were not judged for this attempt, so it is not a pass.

- Links: 1, and it is right (payment refused after approval). The wrong link of attempt 2 is gone. The "moved to Friday" link was not made this time: the model did not mark it as a change.
- p15-1 recovered: the shortened table-row quote is now found on its line.
- p02-1 still missed. The second question was asked, and the model answered with no fact at all: the note told it to leave out a fact the new text does not state, and it read "Will do." that way.

Compiler `gemma-claims-4` changes two sentences only: the prompt and the
second question now say that a short answer such as "Yes" or "Will do"
is the quote for what it agrees to.
