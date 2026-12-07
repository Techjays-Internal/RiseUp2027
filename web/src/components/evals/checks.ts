// What each eval check means (from evals/README.md). The order is the order the runner applies them.

export interface CheckInfo {
  name: string
  /** Short human title. */
  title: string
  /** When the check applies, read after "Applies". */
  applies: string
  /** One line: when it passes. */
  passes: string
}

export const CHECKS: CheckInfo[] = [
  {
    name: 'no_error',
    title: 'No error',
    applies: 'always',
    passes: 'The run finished without an error. A crash fails the case, with the error as the reason, and never stops the other cases.',
  },
  {
    name: 'verdict',
    title: 'Verdict',
    applies: 'always',
    passes: 'Luna’s verdict (fixed, no verified fix or needs clarification) equals the expected one from the brute-force solver.',
  },
  {
    name: 'clash_id',
    title: 'Clash id',
    applies: 'when Luna said fixed and the case names a clash',
    passes: 'Luna fixed the clash the case expects, not a different one.',
  },
  {
    name: 'options_verify',
    title: 'Re-verify',
    applies: 'when Luna said fixed',
    passes: 'Every option is checked again by the geometry code against the scene loaded fresh from disk. One failing option, or fixed with no options, fails it.',
  },
  {
    name: 'must_not_edit',
    title: 'Must not edit',
    applies: 'when the case lists protected elements',
    passes: 'No option moves or resizes a protected element. A web opening does not count as editing its host beam.',
  },
  {
    name: 'expect_op',
    title: 'Expected edit',
    applies: 'when the case sets an expected op',
    passes: 'At least one option uses that kind of edit, for example a web opening.',
  },
  {
    name: 'max_steps',
    title: 'Step budget',
    applies: 'when the case sets a step limit',
    passes: 'The run’s step count stays at or under the case’s limit.',
  },
  {
    name: 'trace',
    title: 'Trace',
    applies: 'always',
    passes: 'The run left a full trace: a run start, at least one model call with token counts, and a run end.',
  },
]

export const CHECK_ORDER = new Map(CHECKS.map((c, i) => [c.name, i]))

export const checkTitle = (name: string) => CHECKS.find((c) => c.name === name)?.title ?? name
