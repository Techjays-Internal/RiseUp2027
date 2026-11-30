# The Enron slice

`messages.jsonl` is one person's mailbox from the Enron email dataset,
cleaned and de-duplicated. It is what the agent searches. `answer_key.json`
holds five real cases found in it.

| | |
|---|---|
| Source | Enron email dataset, 7 May 2015 release, `https://www.cs.cmu.edu/~enron/enron_mail_20150507.tar.gz` |
| Source file | 443,254,787 bytes, SHA-256 `b3da1b3fe0369ec3140bb4fbce94702c33b7da810ec15d718b3fadf5cd748ca7` |
| Mailbox | `maildir/germany-c` (a gas trader and scheduler) |
| Messages | 5,532 |
| Date span | 1999-12-10 to 2002-06-25 (31 months) |
| Size | 9,701,147 bytes |
| SHA-256 of `messages.jsonl` | `e59584e2e7f86cba08c3dc6e1096df80bde47d819e898dda8822a8f7f26d883c` |
| Built on | 2026-12-04, Python 3.14, by `backend/scripts/build_enron_slice.py` |

## Rebuild it

```bash
make data-raw   # once: downloads 443 MB into data/raw/ (git-ignored)
make data       # writes data/mailbox/messages.jsonl and prints the counts
```

Two runs of `make data` gave the same checksum. A test compares the
checksum in `answer_key.json` with the file, so a slice that changes fails
`make check` until its cases are checked again.

## Why this mailbox

Six mailboxes were measured with
`uv run python -I scripts/build_enron_slice.py --profile` (run from
`backend/`). "Unique" is after the cleaning rules below. "Busy months" have
20 or more messages. "Mass mail" is a rough count of broadcasts.

| Mailbox | Raw files | Unique | Size | Busy months | Span | Sent by owner | Mass mail |
|---|---|---|---|---|---|---|---|
| mann-k | 23,381 | 7,529 | 12.4 MB | 18 | 2000-06 to 2001-12 | 64% | 2% |
| **germany-c** | 12,436 | **5,532** | 9.0 MB | 29 | 1999-12 to 2002-06 | 63% | 6% |
| shackleton-s | 18,687 | 10,593 | 19.2 MB | 34 | 1999-05 to 2002-03 | 42% | 8% |
| kitchen-l | 5,546 | 5,206 | 14.4 MB | 13 | 2001-02 to 2002-02 | 22% | 11% |
| taylor-m | 13,875 | 7,637 | 16.1 MB | 38 | 1998-11 to 2001-12 | 25% | 8% |
| farmer-d | 13,032 | 4,941 | 6.6 MB | 26 | 1999-12 to 2002-01 | 15% | 8% |

`germany-c` was chosen because:

- It is inside the target of 2,000 to 6,000 messages with no date cut.
  `mann-k`, `taylor-m` and `shackleton-s` would each need one.
- It has 29 busy months. `kitchen-l` has 13, barely over the 12-month floor.
- 63% of it was written by the owner. Commitments a person made live in
  their sent mail. `farmer-d` (15%) and `kitchen-l` (22%) are mostly inbox.
- The content is gas deals: volumes, prices, capacity contracts, payments.

One thing to know: the last three months (the trigger period) fall after
Enron's bankruptcy. The mail is about winding contracts down. It is still
business mail with commitments, figures and dates.

## Cleaning rules, with counts

| Step | Rule | Removed | Left |
|---|---|---|---|
| Files in the mailbox | | | 12,436 |
| Folders left out | `personal` (62), `calendar` (19), `contacts` (14), `notes` (7), `tasks` (1) | 103 | 12,333 |
| Dates | Unreadable, or outside 1997 to 2002 | 17 | 12,316 |
| Exact duplicates | Same sender, time, subject and body (whitespace ignored) | 6,677 | 5,639 |
| Near duplicates | Same sender, subject and body, sent within 24 hours | 107 | 5,532 |
| Date window | None | 0 | 5,532 |

Notes on the rules:

- **Parsing.** Python's `email` module. Bodies that fail to decode fall
  back to Windows-1252.
- **Dates.** `sent_at` is UTC, ISO 8601.
- **Duplicates.** The same mail sits in several folders (`sent`,
  `all_documents`, `discussion_threads`). One copy is kept and `folders`
  lists every folder it was in.
- **Why 24 hours.** 110 pairs had the same text and a different time. 100
  were 9 or 10 hours apart (a time-zone artifact of the corpus), 7
  more were within 10 hours, and 3 were over 90 hours apart. Those 3 stay.
- **Ids.** `id` is `m-` plus the first 10 hex characters of the SHA-256 of
  sender, time, subject and body. It depends on content, not on position.
  The build stops if two messages get the same id.

## Threads are a heuristic

No message in this mailbox has an `In-Reply-To` or `References` header
(0 of 5,532). So `thread_id` is `t-` plus a hash of the subject, lowercased,
with leading `Re:`, `Fw:` and `Fwd:` removed.

- Different conversations with the same subject share a thread. The largest
  thread has 66 messages.
- A reply whose subject was edited starts a new thread.
- The 169 messages with no subject get a thread each.
- There are 3,135 threads.

## Quoted text is split by pattern

`body` is the new text. `quoted` is everything from the first marker on.

| Marker | Messages |
|---|---|
| No marker (all new text) | 2,784 |
| `-----Original Message-----` | 1,243 |
| `---- Forwarded by ...` | 825 |
| Lotus Notes header (a date line, then `To:`) | 644 |
| A line starting with `>` | 35 |
| `From:` then `Sent:` with no dashes | 1 |

535 messages have an empty `body`: forwards with no comment, and a few
empty mails.

## Known limits

- **The split was spot-checked, not measured.** A few samples per marker
  were read. Replies written between quoted lines, and unusual headers,
  will be split wrongly or not at all.
- **Personal mail remains.** Only personal folders were removed. Private
  notes to family and friends that sit in `sent_items` or `inbox` are still
  in the slice. No case uses them.
- **Mass mailings remain** (about 6%): newsletters and company
  announcements. They are realistic noise for a search.
- **Addresses only.** `from`, `to` and `cc` are lowercased addresses.
  Display names are dropped. Odd addresses in the source, such as
  `l..dinari@enron.com`, are kept as they are.
- **52 messages** still carry quoted-printable leftovers such as `=20`.
- **No attachments.** The corpus has none. A message that says "see
  attached" points at nothing.

## The answer key

`answer_key.json` has one case per behaviour. Every case has
`verified_by: "model"`: a model read the mail and chose them. Nobody has
checked them yet.

| Case | Behaviour | Trigger | What matters |
|---|---|---|---|
| A1 | Hidden constraint | `m-80a445803f`, 2002-06-25: the pipeline says a capacity release back to the original holder starts July 1 | `m-5c247f3bc2`, 2002-03-27, another thread: a request to name a different bidder contact on every later assignment. The owner agreed |
| B1 | Nothing needed | `m-94dfbdd41a`, 2002-06-25: "thanks" | Nothing |
| C1 | Superseded fact | `m-2a517df517`, 2002-06-12: "Let's discuss" (a payment) | Current: `m-f03c035d82`, "No - do not pay". Superseded: `m-4a22f7ea36`, "Yes." five days earlier |
| D1 | Gap | `m-736c12e6e2`, 2002-06-10: was there a settlement that brought in $14,634,671.65? | Nothing before it answers. Four older mails share the company name |
| E1 | Data conflict | `m-80a445803f` again, read for its figures: 35,679 Dth/d, through 4/1/07 | `m-42b72cf6df` and `m-72a7a4b1b2` say 35,465 and 3/31/2007 |

Things a reviewer should weigh:

- **A1 and E1 share a trigger.** One message has both a hidden constraint
  and conflicting figures. The two cases differ in their goal.
- **A1 is a miss by rank, not by vocabulary.** The request shares topic
  words with the trigger. Keyword search finds it at rank 26, behind ten
  other mails about capacity releases. A case with no shared words was not
  found in the time given.
- **C1 leaks half its answer.** The trigger quotes the "do not pay" mail.
  Only the superseded "Yes." has to be found in another thread.
- **D1 proves an absence by search.** The company name, the amount and
  "cash deposits" were searched in subject, body and quoted text before the
  trigger time. That is evidence, not proof.
- **Some facts appear in several mails.** In A1 a second mail quotes the
  request in full. In E1 five more mails repeat the 35,465 figure. Each
  case's `notes` lists them. A check that demands one exact id will fail a
  brief that cites an equally good one.

### Case A1 against plain keyword search

`uv run python -I scripts/keyword_rank.py --case A1` (from `backend/`)
ranks all mail sent before the trigger with BM25, using the words of the
trigger's subject and new text:

```text
trigger  m-80a445803f  2002-06-25T20:16:35Z  release of Iroquois capacity
ranked   4749 earlier messages share a query word
   1  117.87  m-0c36349fa2  2002-01-24  Enron noms
   2  115.14  m-4fbcefd8ba  2002-01-24  [Fwd: Enron noms]
   3  110.20  m-221f7a366d  2002-01-28  [Fwd: [Fwd: Enron noms]]
   4  108.44  m-37c99f81ee  2002-02-06  Iroquois and Tennesse capacity
   5  102.35  m-5c2bcc7a0b  2002-02-06  RE: Iroquois and Tennesse capacity
   6   93.08  m-c21c1b0d59  2002-06-03  FW: Iroquois Contracts
   7   73.30  m-7ac83979d2  2002-05-31  FW: Capacity release
   8   64.72  m-3bf09e0ab8  2002-03-21  Re: Capacity Release
   9   63.97  m-8e1ba048e7  2002-06-24  FW: Capacity release
  10   63.67  m-4c2f0675a7  2002-03-21  RE: Capacity Release
wanted   m-5c247f3bc2  rank 26
```

## Care with real people

The dataset is public, and it is real mail from real people. Personal
folders were left out, quotes in the answer key are one sentence or less,
and nothing here describes a person beyond their role in a case.
