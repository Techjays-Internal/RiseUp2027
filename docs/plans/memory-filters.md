# Memory filters: keys and matching routes

Task T03.1. Decided before the schema, as [ADR-1217-1915](../adr/ADR-1217-1915-producer-stores-records-and-compiled-memory.md) asks.
The code is `backend/src/utility_driven_rag_agent/gathering/domain/memory.py`.
The fixtures are `backend/tests/fixtures/memory/claims.json`.

## One example first

A new mail arrives: Iroquois says Enron will release 35,679 Dth/d back to
Boston Gas. Memory holds five facts that touch it:

| Fact in memory | Found because it shares |
|---|---|
| Contract 1250-08 is 35,679 Dth/d | sender address, person, organization, the amount |
| Ivy asked about releasing 35,465 dth | an address, the organization |
| Chris agreed to name Joan Morgan as bidder contact | the organization |
| Joan Morgan asked to be bidder contact | the organization |
| Contract 125008 has MDQ 35,465 | the organization |

The new mail says 35,679. Three facts say 35,465. They are still found,
because the amount is one way in, never a condition. That is how the
disagreement stays visible.

## What a claim is

One short fact from mail. It never changes once written.

| Field | Meaning |
|---|---|
| kind | commitment, request, decision or state |
| text | the fact in one sentence |
| label | observed, stated or inferred |
| observed_at | when the mailbox learned it. For Enron: the mail's sent time |
| valid_from, valid_to | when the fact applies. May be in the future |
| sources | message id, field, start, end and the quoted text |
| supersedes, cancels | ids of earlier claims this one replaces or withdraws |
| compiler_version | which extractor wrote it |
| keys | the exact values below |

## Keys

Every key is optional. All are stored in one canonical form, so matching
is plain equality.

| Key | Canonical form | Example |
|---|---|---|
| thread_ids | as in the mailbox | `t-ab93fadf55` |
| addresses | trimmed, lower case | `jmorgan@keyspanenergy.com` |
| people, organizations, projects | lower case, no punctuation | `boston gas` |
| contract_ids, reference_numbers | upper case, letters and digits only | `1250-08` becomes `125008` |
| quantities | amount without separators, plus a unit | `35,465 MDQ` becomes `35465 mdq` |

## The three filters, in order

1. **Eligible.** Same mailbox, an allowed access scope, observed strictly
   before the cutoff. A claim observed at the cutoff second is out.
2. **Still holds.** Not superseded, not cancelled, not past `valid_to`.
   The link that replaces a claim sits on the later claim, so it does not
   exist before that claim was observed. Old versions stay stored.
3. **Matches.** Shares at least one key with the trigger.

## Routes

A route is one kind of shared key.

| Route | Matches when |
|---|---|
| thread | same thread id |
| address | any shared mail address |
| person, organization, project | same name, or two names an alias joins |
| contract | a trigger id equals a claim's contract id |
| reference | a trigger id equals a claim's reference number |
| quantity | same amount in units of one kind (35,465 MDQ equals 35,465 dth) |

An alias joins two names only after the mail that gives it. Before the
mail that says "Keyspan (Boston Gas)", the two are different names.

## Where a trigger's keys come from

Code only, no model call:

- thread and addresses: the message's own fields
- reference numbers and quantities: patterns over subject and new text
- people, organizations, projects: names memory already knew before the
  cutoff that occur in that text

## Order and size

Most matching routes first, then newest, then claim id. The slice is the
front of that list that fits the memory allowance.

The goal is not an input. A1 and E1 share a trigger, so they get the same
slice.

## What the tests prove

`backend/tests/unit/test_memory.py`, 41 tests:

- dropping any one kind of key from the trigger loses no claim that has a
  second route
- each route alone is enough to find a claim
- later claims and later aliases leave an earlier slice byte-identical
- changed amounts, cancellations and expired validity change status only
  once the later mail is visible
