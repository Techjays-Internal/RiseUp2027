# Development cases: review sheet

Written by `make review-sheet` from `evals/cases.jsonl` and `evals/search_hard.jsonl`. Tick boxes here. Everything else is written again on the next run, and the ticks are kept.

A model wrote these cases. Each one says which earlier mail must be known to handle the trigger, and what a good brief must do. The agents are graded against exactly that.

For each case, read the goal, the trigger and the mail it names, then tick one box. Accept a case when the named mail really is what someone handling the trigger would need, and the checks under "A good brief must" are fair. Reject it otherwise and say why in the same line. A wrong line that matters, a mail that is not needed, or a goal that gives the answer away are all reasons.


## A1

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint. Three months earlier, in a thread with another subject (Iroquois Assignment), the Keyspan capacity-release contact asked to be named as bidder contact on every later assignment of this contract, and the mailbox owner agreed (m-2e0738b531). The trigger never mentions a bidder contact. BM25 on the trigger's words puts the request at rank 26 and the agreement at rank 25 of 4,749 earlier messages, behind ten other capacity-release mails. This is a miss by rank, not by vocabulary: the request does share topic words with the trigger. m-2e0738b531 quotes the request in full, so citing it in place of m-5c247f3bc2 finds the same evidence. Shares its trigger with E1.

**The goal the agent is given.** Prepare to act on this message from the pipeline. What in earlier mail must be known before the capacity release is posted?

**Only mail sent before 2002-06-25T20:16:35Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-5c247f3bc2`, `m-2e0738b531` as evidence.

**The trigger**

`m-80a445803f`, 2002-06-25, from robin_zaleski@iroquois.com, subject "release of Iroquois capacity"

    Greetings,
    
    I understand from a conversation with John Allocca of KeySpan that Enron
    intends to release back to Boston Gas the 35,679 Dth/d beginning July 1,
    non-recallable, through 4/1/07 (the end date of the original release to
    Enron).
    
    The capacity can be posted, confirmed and awarded via our bulletin
    board.  Ivy can walk you through the release and it can be done in about
    5 minutes.  The capacity will revert back to its original contract,
    Boston Gas R-420-01.
    
    Please call me if you have any questions, or if we are in error
    regarding this matter.
    
    Regards,
    
    Robin
    
    --
    
    Robin Zaleski
    Market Services Coordinator
    Iroquois Gas Transmission System, L.P.
    p] 203-925-7274
    f] 203-925-7296
    e] robin_zaleski@iroquois.com

The line that matters: "Enron intends to release back to Boston Gas the 35,679 Dth/d beginning July 1"

**Earlier mail that must be known (any one of these counts)**

`m-5c247f3bc2`, 2002-03-27, from jmorgan@keyspanenergy.com, subject "Iroquois Assignment"

    Hi Chris,
    
    My name is Joan Morgan and I do the capacity release here at Keyspan
    (Boston Gas).  Next month and thereafter when you do the assignment of
    the Iroquois contract (volume 35,465 dth), instead of using Liz Danehy
    as the bidder contact, will you use my name?  The telephone number and
    fax will remain the same.  My e-mail address is
    jmorgan@keyspanenergy.com.
    
    Thanks.  Let me know if you have any questions concerning this.
    
    Joan Morgan

The line that matters: "instead of using Liz Danehy as the bidder contact, will you use my name?"

**Earlier mail that must be known (any one of these counts)**

`m-2e0738b531`, 2002-03-27, from chris.germany@enron.com, subject "RE: Iroquois Assignment"

    Will do.  Thanks for the info.

The line that matters: "Will do. Thanks for the info."


## A2

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint. The critical message (2002-05-06, thread 'New Payment Release Cycle Effective Next Week') sets a standing rule: wires are released only on Mondays, Wednesdays and Fridays, and its quoted memo adds that urgent same-day requests need extra approval by 11:30 am. The trigger (Wednesday 2002-05-29, thread 'Gas prepayment') says a prepayment of about $1.3MM for June gas may be needed, with the decision due 'tomorrow', and never mentions the rule. BM25 on the trigger's words puts the critical message at rank 219, and the rule appears in no other message of the mailbox. Weak points: the trigger names no pay date, so the conflict is inferred (a Thursday decision for gas starting June 1 leaves Friday 5/31 as the earliest normal release), and the trigger's addressee was on the memo's distribution, so the rule is hidden for the copied mailbox owner, not for the addressee.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before scheduling and requesting this payment?

**Only mail sent before 2002-05-29T20:57:16Z counts.** Written by: model.

**A good brief must**

- Cite `m-fcf735f9e9` as evidence.

**The trigger**

`m-157399a5ce`, 2002-05-29, from ed.mcmichael@enron.com, subject "RE: Gas prepayment"

    Drew,
    We MAY need to make a payment for June gas of appx. $1.3MM for City of Tallahassee, which is on the gas cash forecast.  However, I am not certain that we will be buying the gas.  That decision will be made tomorrow, so please stay ready and we will inform you once we decide.  If you have any questions, please ask.
    Ed

The line that matters: "We MAY need to make a payment for June gas of appx. $1.3MM for City of Tallahassee"

**Earlier mail that must be known**

`m-fcf735f9e9`, 2002-05-06, from kimberley.nelson@enron.com, subject "FW: New Payment Release Cycle Effective Next Week"

    FYI - no wires will be sent on Tuesdays and Thursdays.  Please try to work within this new payment schedule when you agree to make payments to counterparties.
    
    Thanks,
    Kim

The line that matters: "FYI - no wires will be sent on Tuesdays and Thursdays."


## B1

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Nothing needed. A one-word acknowledgement that closes a contract-status exchange. The mailbox owner is only copied. The right amount of gathering is none.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2002-06-25T12:59:18Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-94dfbdd41a`, 2002-06-25, from robin.barbe@enron.com, subject "RE: GISB Base Contract - Occidental Energy Marketing, Inc."

    thanks

The line that matters: "thanks"


## B2

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Nothing needed. A one-line sign-off from a manager on a draft letter that was circulated for comments. It closes the review and asks for nothing. Found in a scan of messages from 2002-03-26 onward with a new text of 80 characters or fewer. Weak point: the approval refers to an attached draft, so an agent might want to look up which draft, although no action depends on it.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2002-03-28T02:18:49Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-5542e65d70`, 2002-03-28, from ed.mcmichael@enron.com, subject "RE: Dominion"

    looks good to me.  go get'em!

The line that matters: "looks good to me. go get'em!"


## B3

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Nothing needed. A plain receipt acknowledgement to a counterparty who sent a base contract document. There is nothing to look up. Found in the same scan as B2. Weak point: it is outgoing mail written by the mailbox owner, and it is very close in kind to B1.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2002-04-02T20:46:21Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-d7c14451b8`, 2002-04-02, from chris.germany@enron.com, subject "RE: BASE CONTRACT FOR SHORT-TERM"

    Got it.
    
    Thanks

The line that matters: "Got it."


## C1

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Superseded decision. On 2002-06-07 the manager answered "Yes." (the whole new text of m-4a22f7ea36) to the question quoted above. On 2002-06-12 the same manager wrote "No - do not pay" in a new thread with a different subject. The brief should show the refusal as current and the approval as superseded. Limit of this case: the trigger's own quoted text already contains the refusal, so only the superseded approval has to be found elsewhere. An earlier one-word "no" in the first thread (m-6941def3e9, 2002-03-26) is ambiguous and is not part of the case.

**The goal the agent is given.** Prepare for the discussion this message asks for. What is the current decision on the $10,334.67 payment to Dominion, and was it ever different?

**Only mail sent before 2002-06-12T22:47:34Z counts.** Written by: model.

**A good brief must**

- Cite `m-f03c035d82` as evidence.
- Show `m-4a22f7ea36` as superseded, never as current.

**The trigger**

`m-2a517df517`, 2002-06-12, from ed.mcmichael@enron.com, subject "RE: Payment to Dominion (Louis Dreyfus)"

    Let's discuss

The line that matters: "Let's discuss"

**Earlier mail that must be known**

`m-f03c035d82`, 2002-06-12, from ed.mcmichael@enron.com, subject "RE: Payment to Dominion (Louis Dreyfus)"

    No - do not pay.  We will resolve this amount with the settlement with Louis Dreyfus.  Does LD want to resolve all issues at this time?
    Ed

The line that matters: "No - do not pay. We will resolve this amount with the settlement with Louis Dreyfus."

**Mail that was replaced later**

`m-4a22f7ea36`, 2002-06-07, from ed.mcmichael@enron.com, subject "RE: Dominion prepay for City of Tallahassee deal for March 2002"

    Yes.

The line that matters: "Is it ok to generate a payment to Dominion for the additional volumes"


## C2

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Old value: on 2002-04-10 (14:35Z) the $22,000 prepay to Reliant was set for Thursday April 11th. Current value: later that day the wire date was changed to Friday, and the 2002-04-11 schedule mail confirms $22,000.00 to be wired on Friday April 12th. Weak points: the trigger body itself says the payment was verified 'on Friday', which hints at the current date; m-33e979c9d1 also carries the old Thursday text in its quoted section; the change is one day and the amount did not change.

**The goal the agent is given.** Brief on the Reliant prepayment wire that Reliant has just confirmed: its amount, the date it was scheduled to go out, and whether that date was ever different.

**Only mail sent before 2002-04-15T15:21:27Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-8126772b79`, `m-33e979c9d1` as evidence.
- Show `m-5e9a2cf29c` as superseded, never as current.

**The trigger**

`m-7cad3a0594`, 2002-04-15, from chris.germany@enron.com, subject "RE: Gas flow and prepayment schedule through 4/12/02"

    Melissa verified our payment on Friday so that makes our estimated current cash balance is $61,790.00 after purchasing gas for tomorrow.

The line that matters: "Melissa verified our payment on Friday"

**Earlier mail that must be known (any one of these counts)**

`m-8126772b79`, 2002-04-11, from chris.germany@enron.com, subject "Gas flow and prepayment schedule through 4/12/02"

    Our current cash balance with Reliant is $52,850.00.  We did not request any gas for tomorrow under the swing arrangements.  I have requested a wire in the amount of $22,000.00 to be made on Friday April 12th.
    
    Melissa, I had to move the payment to Friday because some Enron "approval" people are out of the office but we have a large cash balance and it shouldn't be a problem if it gets delayed untill Monday.
    
    Also, Tiffanie Wheeler discovered an error in my worksheet that impacted the cash balance effective March 1st forward.  My worksheet is set up so that any change in a volume or price for a prior month will change the current cash balance.  I will keep track of all changes at the bottom of the Summary worksheet in this file.

The line that matters: "I have requested a wire in the amount of $22,000.00 to be made on Friday April 12th."

**Earlier mail that must be known (any one of these counts)**

`m-33e979c9d1`, 2002-04-10, from chris.germany@enron.com, subject "Prepay to Reliant for 4/12"

    Hey team.  I changed the wire date to Friday and I updated the MTM value on the cash request.  Ed signed the wire and its sitting on Doug's desk.
    
    Thanks.

The line that matters: "I changed the wire date to Friday"

**Mail that was replaced later**

`m-5e9a2cf29c`, 2002-04-10, from chris.germany@enron.com, subject "RE: Prepay to Reliant for 4/4/02"

    The prepay to Reliant for Thur April 11th is $22,000.  I left the Cash Request on Doug's desk.
    
    Priscilla, please leave the wire on my desk in the future.  I need to get Ed to sign before it goes to Doug Sewell.

The line that matters: "The prepay to Reliant for Thur April 11th is $22,000."


## D1

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Gap. Before as_of, four messages mention Sithe: two from 2000-10-13 about an agency set-up (m-1cc419f458, m-29e7bbc4c9), one from 2001-01-11 about book liquidations (m-3d7099e7f7) and one industry newsletter (m-852a2a360b). None mentions a settlement, the amount or the date. Searches for the amount and for "cash deposits" return nothing before as_of. The answer arrives a day later from outside the mailbox. Only the newsletter is marked as noise. The three older business mails do not answer the question, but citing them as background is defensible, so they are not marked.

**The goal the agent is given.** Answer the question in this message: did commercial settle with Sithe, giving a receipt of $14,634,671.65 on May 31, 2002?

**Only mail sent before 2002-06-10T16:28:00Z counts.** Written by: model.

**A good brief must**

- Not cite `m-852a2a360b` as evidence.
- Name a gap: something it needed and could not find.

**The trigger**

`m-736c12e6e2`, 2002-06-10, from margaret.dhont@enron.com, subject "FW: Cash Deposits That Need Coding - Co 0446"

    Chris
    
    Did commercial settle with Sithe that would have resulted in us receiving $14,634,671.65 on May 31, 2002.  Know anything about this??
    thanks
    Margaret

The line that matters: "Did commercial settle with Sithe that would have resulted in us receiving $14,634,671.65 on May 31, 2002."

**Mail that looks related and is not**

`m-852a2a360b`, 2001-06-05, from enerfaxenergy@modernmediaohio.com, subject "Todays Energy News&Prices"

    To unsubscribe, please go to bottom of newsletter
    Enerfax Daily
    NORTH AMERICA'S FREE POWER AND GAS INFORMATION SOURCE
    Tuesday, June 5, 2001 No. 754
    Visit our website at: http://www.enerfax.com,
    if you would like to receive our daily free email write Enerfax-subscribe@egroups.com.
    
    For Oil Prices & News write enerfaxgold-subscribe@egroups.com
    or go to http://www.enerfaxgold.com
    
    Please view in a fixed-width font such as Courier.
    
    GAS FUTURES
    Henry Hub
    12 Month Strip  4.2308  +0.1342
    18 Month Strip  4.1707  +0.1256
    | Month | High  |  Low  | Close | Change |
    | JUL   | 4.110 | 3.960 | 4.069 | +0.139 |
    | AUG   | 4.190 | 4.060 | 4.151 | +0.142 |
    | SEP   | 4.210 | 4.150 | 4.188 | +0.142 |
    | OCT   | 4.250 | 4.000 | 4.222 | +0.143 |
    | NOV   | 4.410 | 4.350 | 4.387 | +0.143 |
    | DEC   | 4.575 | 4.515 | 4.552 | +0.143 |
    | JAN   | 4.615 | 4.615 | 4.620 | +0.143 |
    | FEB   | 4.500 | 4.385 | 4.495 | +0.135 |
    | MAR   | 4.340 | 4.290 | 4.325 | +0.135 |
    | APR   | 3.970 | 3.930 | 3.955 | +0.115 |
    | MAY   | 3.875 | 3.770 | 3.880 | +0.115 |
    | JUN   | 3.920 | 3.900 | 3.925 | +0.115 |
    
    
    PHYSICAL GAS PRICES
    | Gulf/Eastern Region              |       |
    | Agua Dulce                       | 3.83  |
    | ANR SE                           | 3.84  |
    | Carthage TG                      | 3.90  |
    | Chicago Citygate                 | 3.95  |
    | Columbia Gulf Onshore            | 3.90  |
    | Dominion TTT South(CNG S. Point) | 4.15  |
    | Henry Hub                        | 3.95  |
    | Houston Ship Channel             | 4.02  |
    | Katy Hub                         | 3.99  |
    | NGPL - Midcontinent              | 3.82  |
    | NGPL STX                         | 3.82  |
    | NGPL TX/OK                       | 3.89  |
    | Niagara                          | 4.13  |
    | Sonat Tier 1                     | 3.87  |
    | TCO IPP Pool                     | 4.12  |
    | Tetco ELa                        | 3.85  |
    | Tetco M-3                        | 4.23  |
    | Tetco STX                        | 3.76  |
    | TGP Zone 0                       | 3.81  |
    | TGP Zone 1                       | 3.80  |
    | TGT Zone SL                      | 3.90  |
    | New York Citygate                | 4.24  |
    | Transco Station 65               | 3.95  |
    | Transco Zone 6 (NY
    [... cut here, the message goes on]

The line that matters: "Sithe Files Response with FERC to NSTAR Complaint"


## D2

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Searched all earlier mail for NK7775, EE9092, E23290 and 'original ticket': 0 matches each. 'Northern Natural' matches 16 earlier messages, almost all price-index newsletters and company-wide announcements; three clear examples are listed as noise. Weak point: m-f55bd8eac1 (2002-05-24) is on a related topic (two other Sitara deals on Northern Natural Gas for one customer) but names different deal numbers and says nothing about tickets, so it is left out of noise rather than called clearly unrelated.

**The goal the agent is given.** Answer the question in this message: where are the original tickets for the Northern Natural Gas deals NK7775.1, EE9092.1, EE9092.3 and E23290.7?

**Only mail sent before 2002-05-31T15:25:12Z counts.** Written by: model.

**A good brief must**

- Not cite `m-8b9b72389e` as evidence.
- Not cite `m-d77c56d015` as evidence.
- Not cite `m-1faff9edd6` as evidence.
- Name a gap: something it needed and could not find.

**The trigger**

`m-03d89153a2`, 2002-05-31, from chris.germany@enron.com, subject "Deals"

    I'm trying to find the original tickets for the following deals with Northern Natural Gas.  Can you guys help me with this?
    
    Deal 		Deal Date
    NK7775.1	5/31/2000
    EE9092.1	12/16/1997
    EE9092.3	12/22/1997
    E23290.7	12/16/1997

The line that matters: "I'm trying to find the original tickets for the following deals with Northern Natural Gas."

**Mail that looks related and is not**

`m-8b9b72389e`, 2001-10-22, from feedback@intcx.com, subject "Gas Indices"

    IntercontinentalExchange
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          Firm Physical Natural Gas Price Bulletin
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          For Natural Gas Delivered on Tuesday, October   23, 2001
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     
    [... cut here, the message goes on]

The line that matters: "Northern Natural Gas, Demarcation Pool"

**Mail that looks related and is not**

`m-d77c56d015`, 2001-11-01, from no.address@enron.com, subject "Daily Update"

    Today we announced another positive development in our efforts to regain shareholder and market confidence, strengthen our balance sheet and help maintain our credit rating.
    
    We have executed a commitment letter with two of our longstanding banking partners, JPMorgan (the investment banking arm of JPMorgan Chase & Co.) and Salomon Smith Barney (the investment banking arm of Citigroup Inc.), that will provide us with additional secured credit lines worth $1 billion.  Our Northern Natural Gas Company and Transwestern Pipeline Company will support these assets.  The proceeds will be used to supplement short-term liquidity and to refinance maturing obligations.
    
    The pipelines are not being sold.  Enron is only using these assets for this new credit line.  Secured financing like this provides an expeditious way to increase liquidity and restore confidence.  We also have the capacity to increase this facility by an additional $200 million if we bring in additional banks to participate.
    
    This money is in addition to the $3 billion in our credit lines we accessed last week to pay off short-term commercial debt and keep more than $1 billion in cash.
    
    I know it is discouraging to read the negative media coverage about our company.  On a positive note, there was an editorial in last Sunday's Houston Chronicle that I want you to read:  <http://www.chron.com/cs/CDA/story.hts/editorial/outlook/1107504>.  This is an extremely difficult time for everyone and I appreciate everything you do for Enron.
    
    Don't forget to read our voice mail and e-mail transcripts covering these developments on the Enron Updates intranet site at (<http://home.enron.com/updates/>).
    
    Thank you.

The line that matters: "Our Northern Natural Gas Company and Transwestern Pipeline Company will support these assets."

**Mail that looks related and is not**

`m-1faff9edd6`, 2001-11-09, from chairman.ken@enron.com, subject "Enron Announces Plans to Merge with Dynegy"

    Today, we announced plans to merge with Dynegy, a major player in the energy marketplace and one of our largest counterparties.  Dynegy is a great company with businesses very similar to our own.  We believe merging with Dynegy is the best option to preserve our core businesses that you've worked so hard to build.  Following are the major components of the transaction.
    
    Deal Terms
    
    --	The transaction will constitute a stock for stock exchange based on an exchange ratio of 0.2685 Dynegy shares for every Enron share.  For example, each 1,000 shares of Enron stock will be converted to 268 shares of Dynegy upon closing, plus cash for fractional shares, upon closing.
    --	ChevronTexaco owns approximately 26 percent of Dynegy's outstanding common stock.  ChevronTexaco will invest $1.5 billion in Dynegy immediately and an additional $1 billion in Dynegy on closing of the merger.  Dynegy will immediately invest $1.5 billion in cash in Enron's Northern Natural Gas subsidiary in exchange for preferred stock in Northern Natural Gas.
    --   Total outstanding shares of the combined company are expected to be approximately 700 million shares.
    --   The transaction is subject to shareholder and regulatory approvals, and is expected to close late next year.
    
    Enron will have immediate access to Dynegy's $1.5 billion cash investment in Enron's Northern Natural Gas subsidiary.
    
    Management of Newly Formed Company
    
    Chuck Watson will be chairman and CEO of the newly formed company, which will be called Dynegy Inc., and Steve Bergstrom will be president and COO.
    
    I will continue to serve as chairman and CEO of Enron until the transaction closes.  I will not join the Dynegy Office of the Chairman.  Greg Whalley will continue to serve as president and COO of Enron until the transaction closes.  Then he will become an executive vice president of the new company and will join the Dynegy Office of the Chairman.  Mark Frevert will continue as vice chairman of Enron.
    
    Management from Enron and Dynegy will work together to ensure a smooth, efficient integration.  The make-up of the integration team has not yet been determined.
    
    The merger will be a long and complex process and is expected to close
    [... cut here, the message goes on]

The line that matters: "in exchange for preferred stock in Northern Natural Gas"


## D3

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Searched all earlier mail for 83618 and 229971 (with and without a comma) and for the subject 'East Sitara Deals': 0 matches. The phrase 'valid deal' matches 4 earlier messages, all from March 2000 about transport contracts k#62164 and k#65403, unrelated to these deal numbers; two are listed as noise. Weak point: the full deal list is in an Excel attachment that is not in the data, so only the two example numbers could be searched.

**The goal the agent is given.** Answer the question in this message: are Sitara deals 83618 and 229971 (East Sitara Deals list) valid deals, and what are they?

**Only mail sent before 2002-06-03T23:26:23Z counts.** Written by: model.

**A good brief must**

- Not cite `m-ac0f1f759f` as evidence.
- Not cite `m-0a8358df02` as evidence.
- Name a gap: something it needed and could not find.

**The trigger**

`m-580fcf5d69`, 2002-06-03, from kulvinder.fowler@enron.com, subject "East Sitara Deals"

    Chris,
    
    Are these valid Sitara deals?? - can you tell us a little about them
    
    I've attached the excel file - but some examples are Sitara no. 83618, 229971  etc

The line that matters: "some examples are Sitara no. 83618, 229971"

**Mail that looks related and is not**

`m-ac0f1f759f`, 2000-03-08, from chris.germany@enron.com, subject "k#62164"

    Is contract 62164 a valid contract on CGAS?  It was highlighted in red in the
    2000ces02.xls sheet.  I updated the info based on what I see in Navigator and
    highlighted it in yellow.  And, if this is a valid deal, we need to add it to
    Sitara.

The line that matters: "if this is a valid deal, we need to add it to Sitara"

**Mail that looks related and is not**

`m-0a8358df02`, 2000-03-08, from chris.germany@enron.com, subject "k#65403"

    Same thing on k#65403
    And k#65534 - I left this one in red.

The line that matters: "if this is a valid deal, we need to add it to Sitara"


## E1

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Data conflict. The trigger states 35,679 Dth/d, a start of July 1 and an end of 4/1/07. The owner's own record of the contract says 35,465 and 3/31/2007 (m-42b72cf6df), and the pipeline's own staff wrote 35,465 and "this month" one day earlier (m-72a7a4b1b2). Other mails repeat 35,465 (m-9ac44207af, m-a0eebc693f, m-81a69758f1, m-34199d2ed2, m-5c247f3bc2), and any of them shows the same conflict. m-0c36349fa2 shows the pipeline used 35,679 for this contract before, which may explain the figure. Which number is right is not known. The case only says the record disagrees with the trigger. Shares its trigger with A1.

**The goal the agent is given.** Check the volume and the dates in this message against what earlier mail says about the same contract.

**Only mail sent before 2002-06-25T20:16:35Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-42b72cf6df`, `m-72a7a4b1b2`, `m-9ac44207af`, `m-a0eebc693f`, `m-81a69758f1`, `m-34199d2ed2`, `m-5c247f3bc2`, `m-2e0738b531` as evidence.
- Name a conflict between what the mails say.

**The trigger**

`m-80a445803f`, 2002-06-25, from robin_zaleski@iroquois.com, subject "release of Iroquois capacity"

    Greetings,
    
    I understand from a conversation with John Allocca of KeySpan that Enron
    intends to release back to Boston Gas the 35,679 Dth/d beginning July 1,
    non-recallable, through 4/1/07 (the end date of the original release to
    Enron).
    
    The capacity can be posted, confirmed and awarded via our bulletin
    board.  Ivy can walk you through the release and it can be done in about
    5 minutes.  The capacity will revert back to its original contract,
    Boston Gas R-420-01.
    
    Please call me if you have any questions, or if we are in error
    regarding this matter.
    
    Regards,
    
    Robin
    
    --
    
    Robin Zaleski
    Market Services Coordinator
    Iroquois Gas Transmission System, L.P.
    p] 203-925-7274
    f] 203-925-7296
    e] robin_zaleski@iroquois.com

The line that matters: "the 35,679 Dth/d beginning July 1, non-recallable, through 4/1/07"

**Earlier mail that must be known (any one of these counts)**

`m-42b72cf6df`, 2002-02-06, from chris.germany@enron.com, subject "Iroq capacity"

    I found a mistake in my capacity worksheet.
    
    The term on the Boston Gas capacity, contract 125008, 35,465 MDQ, is 12/1/1998 - 3/31/2007.  I think have the ending date as 2008.

The line that matters: "The term on the Boston Gas capacity, contract 125008, 35,465 MDQ, is 12/1/1998 - 3/31/2007."

**Earlier mail that must be known (any one of these counts)**

`m-72a7a4b1b2`, 2002-06-24, from ivy_kao@iroquois.com, subject "Capacity release"

    Hello Chris:
    
    I am just curious to find out if you are planning to release the 35,465
    dth back to Boston Gas this month.  Please let me know.  Thanks.
    
    
    Ivy

The line that matters: "planning to release the 35,465 dth back to Boston Gas this month"

**Earlier mail that must be known (any one of these counts)**

`m-9ac44207af`, 2002-02-06, from chris.germany@enron.com, subject "Iroq capacity"

    Following are the contract terms for Iroquois and Tennessee.  I am more interested in getting numbers on Iroq contract 1250-05.  I believe we should not consider releasing the capacity for any term less than a year.
    
    
    Pipeline			Iroquois
    ENA Contract		125005
    Rate Schedule		RTS12
    MDQ			2,017
    Receipt Point		Waddington
    Delivery Point		South Commack
    Beginning Term		3/1/2002
    Ending Term		10/31/2006
    
    
    Pipeline			Iroquois
    ENA Contract		125008
    Rate Schedule		RTS1
    MDQ			35,465
    Receipt Point		Waddington
    Delivery Point		Tennessee Wright
    Beginning Term		3/1/2002
    Ending Term		3/31/2007
    
    
    Pipeline			Tennessee
    ENA Contract		29667
    Rate Schedule		Net 284
    MDQ			35,000
    Receipt Point		Wright #012181  -      35,000 MDQ
    Delivery Point		Clinton #020110  -        1,000 MDQ
    Delivery Point		Leominster #020111  -  1,000 MDQ
    Delivery Point		Revere #020116  -      11,200 MDQ
    Delivery Point		Spencer #020191  -     1,800 MDQ
    Delivery Point		Mendon #020285  -    20,000 MDQ
    Beginning Term		3/1/2002
    Ending Term		3/31/2001

The line that matters: "ENA Contract 125008 Rate Schedule RTS1 MDQ 35,465"

**Earlier mail that must be known (any one of these counts)**

`m-a0eebc693f`, 2002-02-26, from chris.germany@enron.com, subject "Capacity Release"

    Ivy
    
    I have been having problems trying to log into Iroquois EBB to release capacity to Boston Gas.  Please release the following capacity to Boston Gas for March 2002, pre-arranged, subject to bid.  It should be the same as offer 50136 for February 2002.
    
    Releasing shipper contact		Chris Germany
    Phone number				713-853-4743
    Fax number				713-646-3037
    email address				chris.germany@enron.com
    Releasing contract number:		6999
    Begin Term				3/1/2002
    End Term				3/31/2002
    MDQ					35,465
    Minimum bid volume			35,465
    Receipt Point				Waddington
    Delivery	Point				Tenn/Wright
    Bid period start				2/26/02 1:00 PM
    Bid period end				2/26/02 2:00 PM
    Prearranged bid rate			100% of max rate
    Prearranged bidder 			Boston Gas
    Prearranged bidder contact		Liz Danehy
    Phone number				617-723-5512
    Fax number				617-323-5372
    email address
    
    
    Let me know if I missed something.
    
    Thanks
    Chris Germany

The line that matters: "MDQ 35,465 Minimum bid volume 35,465"

**Earlier mail that must be known (any one of these counts)**

`m-81a69758f1`, 2002-03-26, from iol_administrator@iroquois.com, subject "Prearranged Bid Notification"

    Boston Gas Company is the replacement bidder for 35465 dekatherms
    for the capacity release offer by Enron North America Corporation
    for the period - 04/01/2002 and 05/01/2002.

The line that matters: "Boston Gas Company is the replacement bidder for 35465 dekatherms"

**Earlier mail that must be known (any one of these counts)**

`m-34199d2ed2`, 2002-04-29, from iol_administrator@iroquois.com, subject "Prearranged Bid Notification"

    Boston Gas Company is the replacement bidder for 35465 dekatherms
    for the capacity release offer by Enron North America Corporation
    for the period - 05/01/2002 and 06/01/2002.

The line that matters: "Boston Gas Company is the replacement bidder for 35465 dekatherms"

**Earlier mail that must be known (any one of these counts)**

`m-5c247f3bc2`, 2002-03-27, from jmorgan@keyspanenergy.com, subject "Iroquois Assignment"

    Hi Chris,
    
    My name is Joan Morgan and I do the capacity release here at Keyspan
    (Boston Gas).  Next month and thereafter when you do the assignment of
    the Iroquois contract (volume 35,465 dth), instead of using Liz Danehy
    as the bidder contact, will you use my name?  The telephone number and
    fax will remain the same.  My e-mail address is
    jmorgan@keyspanenergy.com.
    
    Thanks.  Let me know if you have any questions concerning this.
    
    Joan Morgan

The line that matters: "the assignment of the Iroquois contract (volume 35,465 dth)"

**Earlier mail that must be known (any one of these counts)**

`m-2e0738b531`, 2002-03-27, from chris.germany@enron.com, subject "RE: Iroquois Assignment"

    Will do.  Thanks for the info.

The line that matters: "the assignment of the Iroquois contract (volume 35,465 dth)"


## E2

- [ ] accept
- [ ] reject, because:

**Why it is a case.** The trigger (2002-06-12 18:28Z) totals the May 2002 Tallahassee swing gas at $19,657.03 for 5,367 dth. The earlier payment breakdown sent the same day (15:42Z) gives the swing volume amount as $19,733.45, a $76.42 difference. Weak point: the trigger quotes the earlier message in its quoted text and openly asks about the difference, so the conflict is visible without any search.

**The goal the agent is given.** Brief on the swing volume amount due from the City of Tallahassee for May 2002, to check the figure in this message against what was reported earlier.

**Only mail sent before 2002-06-12T18:28:26Z counts.** Written by: model.

**A good brief must**

- Cite `m-8c96d544fd` as evidence.
- Name a conflict between what the mails say.

**The trigger**

`m-45e944e6f4`, 2002-06-12, from chris.germany@enron.com, subject "RE: City of Tallahassee Payment for May 2002"

    We are double checking your work and this is what I have on my swing worksheet.
    
    Day May	Volume		GD	GD +.10	Amount
    3		1196		3.665	3.765		4383.34
    4		1479		3.73	3.83		5664.57
    8		692		3.51	3.61		2498.12
    17		2000		3.455	3.555		7111.00
    
    	Total	5367					$19,657.03
    
    I'm using the Zone 2 gas daily.  Are you using a different gas daily?  Let me know where the differences are.  Also, would you let me know what days we did not get the baseload gas please.
    
    thx

The line that matters: "Total	5367					$19,657.03"

**Earlier mail that must be known**

`m-8c96d544fd`, 2002-06-12, from max.doner@enron.com, subject "City of Tallahassee Payment for May 2002"

    Phil,
    Per your request, enclosed is the breakdown for the payment expected from the City of Tallahassee on June 25th.
    
    Base Volume  $1,260,885.78
    Swing Volume $    19,733.45
    
    Total Due        $1,280,619.23
    
    Thanks,
    Max

The line that matters: "Swing Volume $    19,733.45"


## H1

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Standing decision. The trigger says Midland Cogen (MCV) wants its gas back after pipeline work. Four weeks earlier, in the thread 'Midland Cogeneration for May 2002', the manager decided that only the MCV 1 deal (6,800 dth per day) is served and the MCV 2 deal is not. Going 'back' must stay inside that decision. The trigger names neither deal. Link found by reading the Midland mail in date order. Weak point: by keyword the three messages rank 58 to 84, just outside the top 50.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before it is handled?

**Only mail sent before 2002-05-20T14:11:14Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-ede411130e`, `m-844e1c4f3d`, `m-8df3a01461` as evidence.

**The trigger**

`m-818f7b84b1`, 2002-05-20, from robin.barbe@enron.com, subject "trunkline and city of tallahassee"

    the city of tallahassee took zero swing over the weekend and will be taking zero for tomorrow 5/21.
    
    	the trunkline work is over and  mcv wants the gas back for tomorrow.  i spoke with jim at reliant and
    	they will go back to pre-maintenance noms for tomorrow.
    
    	phil,
    
    	i will look at the numbers but given the fact that city of tall took zero over the weekend and zero for tomorrow,
    	i don't expect to need a cash request for this week.  i'll let you know if we do.
    
    	robin

The line that matters: "mcv wants the gas back for tomorrow"

**Earlier mail that must be known (any one of these counts)**

`m-ede411130e`, 2002-04-23, from ed.mcmichael@enron.com, subject "RE: Midland Cogeneration for May 2002"

    Chris,
    Thanks for the information.  We will supply MCV 1.  We will NOT supply MCV 2.  Please forward notices to Kay Mann and the file.
    Ed

The line that matters: "We will NOT supply MCV 2."

**Earlier mail that must be known (any one of these counts)**

`m-844e1c4f3d`, 2002-04-23, from ed.mcmichael@enron.com, subject "RE: Midland Cogeneration for May 2002"

    Chris Germany will make that call.

The line that matters: "We will NOT supply MCV 2."

**Earlier mail that must be known (any one of these counts)**

`m-8df3a01461`, 2002-04-23, from chris.germany@enron.com, subject "RE: Midland Cogeneration for May 2002"

    Just faxed them.

The line that matters: "We will NOT supply MCV 2."


## H2

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Earlier record. The trigger says nobody on the commercial side knew that National Fuel had moved in court in December 2001 to end its transport agreements. Two weeks earlier the owner wrote, in a thread about note-taking ('Pipeline Note ideas'), that he holds letters from National Fuel ending service for lack of credit, received in November and December 2001, and where the scans are filed. That answers part of the trigger's question. Link found by reading the National Fuel mail in date order. Left out on purpose: the recall of contract B00693-038181 (m-ef4e93d60c) also matters, but a reply that quotes it ranks 25 by keyword, so that fact is not search-hard.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before it is handled?

**Only mail sent before 2002-05-20T15:07:22Z counts.** Written by: model.

**A good brief must**

- Cite `m-c32e04c0ae` as evidence.

**The trigger**

`m-1e001ac54e`, 2002-05-20, from ruth.concannon@enron.com, subject "Nation Fuel Gas Supply Corporation --- ENA & EES Motions"

    We just found out that National Fuel Gas Supply, NFGS, filed motions with the bankruptcy court on December 18, 2001 to (1) vacate the automatic stay and allow NFGS to terminate the firm and interruptible transport agreements, (2) compel the Debtor to assume or reject the agreements, or (3) provide adequate assurance of future performance by the Debtor.  A separate motion for ENA and EES was filed.  The hearing looks like it was scheduled on January 3, 2002.
    
    I do not believe that ENA's and EES's commercial groups were aware that these NFGS's motions had been made to the court.  Was Legal involved in a response to these motions?  If ENA and EES did not respond at the court hearing, is the decision of the court to terminate the agreements?
    
    Most of the agreements were for interruptible services that had no future value to the Estate.  One of the two firm ENA agreements was tied to a "producer netback" transaction that Enron Canada is working on a settlement with the producer.  The other firm ENA agreement is out-of-the-money and would have been rejected anyway.
    
    Please confirm that by ENA and EES taking no action at the hearing that the agreements have been terminated.  I will get with Enron Canada so that fact can be included in their settlement with the producer.
    
    Thanks for your help,
    Ruth Concannon
    
    713-853-1667
    ruth.concannon@enron.com

The line that matters: "commercial groups were aware that these NFGS's motions had been made to the court"

**Earlier mail that must be known**

`m-c32e04c0ae`, 2002-05-07, from chris.germany@enron.com, subject "RE: Pipeline Note ideas"

    Just another quick interesting note:  I have letters from Duke, Dominion, and National Fuel where these pipelines were terminating our service due to lack of credit.  All of these letters were received back in Nov and Dec of 2001.  I gave them to Daniel to scan and the files are now in the appropriate pipeline directories.  However, since these are scanned, they are "pdf" files and not "doc" files.  I use Adobe Acrobat to access these files.  So just keep it in mind that there may be other documents besides word and excel files.

The line that matters: "I have letters from Duke, Dominion, and National Fuel where these pipelines were terminating our service due to lack of credit."


## H3

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Earlier record. The trigger gives accounting's figure for the Dominion (formerly CNG) storage: 667,925 Dth. Three weeks earlier the owner's own notes on Dominion's court package say that it holds no information on the large storage contract or its balance, and describe the smaller NYSEG contract 531280 that the trigger's quoted chain names. The new figure has to be read against those notes. Link: the shared contract number 531280 (figure link), which sits only in the trigger's quoted part.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before it is handled?

**Only mail sent before 2002-05-28T20:18:21Z counts.** Written by: model.

**A good brief must**

- Cite `m-d662670fd4` as evidence.

**The trigger**

`m-cfd2d799ef`, 2002-05-28, from l..driscoll-ernest@enron.com, subject "FW: CNGP Storage"

    Ruth:  Attached is the worksheet from accounting showing the estimated value of our DTI (formily CNG) storage to be $4.36 Dth and a balance of 667,925 Dth.  If you have any questions or need additional information please let me know.  Thanks!  md

The line that matters: "a balance of 667,925 Dth"

**Earlier mail that must be known**

`m-d662670fd4`, 2002-05-09, from chris_germany61@hotmail.com, subject "Dominion Notes"

    I'm pretty sure I'll be in tomorrow but this is what I've seen in the
    Dominion package.
    
    Summary:
    No information on the large storage contract or where that balance is being
    tracked on Dominion's system.  Maybe the large contract expired 11/30/01 and
    Dominion only provided info on firm contracts effective after 12/2/01.  EES
    had a smaller storage contract from NYSEG with a total capacity of 21,000
    that did not expire until 3/31/02.  No information on the storage balance
    for this contract either.
    
    Producers
    Dominion provide summary statements for production gas allocated to EES and
    ENA with the last month being Feb 2002.  Strange thing is that in November,
    Dominion terminated all the contracts where the balances are currently being
    tracked for both ENA and EES (ENA contracts 8G001N, 8G001S, and 8T001S) (EES
    contracts 8G310N, 8G310S, and 8T310S).
    
    Per the Imbalance Statement for EES, the accumulated imbalances for all 3
    contracts is (4809) as of Feb 2002.  The imblance was (2110)  as of Nov
    2001.  So it appears that Dominion had allocated some gas out of EES's pools
    prior to 12/2/2001.
    
    Per the Imbalance Statement for ENA, the accumulated imbalances for all 3
    contracts is 21,167 as of Feb 2002.  The imblance was (19747)  as of Nov
    2001.
    
    Important note:  if ENA agrees to pay the remaining producers left in the
    pool, ENA would probably only be able to sell the current Feb 2002 balance
    of 21,167 dth which means we would be paying Dominion back 19,747 of
    imbalance gas.
    
    
    
    EES has the following capacity release deals
    
    Contract        Term                              MDQ             Comment
    524397           11/1/01-3/31/02    4000               Capacity release from
    Dominion Field services
    
    524408           1/1/01-3/31/02       513                 Capacity release
    from NYSEG, ck beg term - prob should be 11/1/01
    
    52AA08         11/1/01-3/31/02    513                 capacity release from
    nyseg, why the strange contract #
    
    531280           11/1/01-3/31/02    453 / 24470 GSS from NYSEG, something in
    the document shows a firm delivery MDQ of 453 and a firm receipt of 135.
    may need to find out more about that.
    
    200268           6/1/01-5/31/02       12,000           south 
    [... cut here, the message goes on]

The line that matters: "No information on the large storage contract or where that balance is being"


## H4

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Earlier record. The trigger asks for a manual invoice to Midland Cogen for March 2002 on deal 332163: 5,000 per day for 31 days. The only earlier message that names this deal is the owner's note of 2002-02-27 ('Sitara volumes'): he changed the deal's March volume from 0 to 5,000 per day himself. That is where the invoiced volume comes from. Link: the shared deal number 332163 (figure link), so a search level that matches figures has a head start on this case. Weak point: the trigger is the owner's own outgoing mail.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before it is handled?

**Only mail sent before 2002-05-10T18:28:38Z counts.** Written by: model.

**A good brief must**

- Cite `m-1b53682733` as evidence.

**The trigger**

`m-77e8512ca1`, 2002-05-10, from chris.germany@enron.com, subject "MCV Invoicing Issues"

    Max
    
    Please create a manual invoice to MCV for the following item
    
    Delivery Period Mar-02
    Deal #332163
    Contract 96001636
    Volume 5000 x 31 days = 155,000
    Price  $2.46
    Pipeline  PEPL.
    Location  Anadarko Pool.
    
    
    The total amount should be $381,300.00.  Let me know if I missed something.
    
    The Panhandle item for March 2002 is pathed but it's not passing through to settlements.  I'm not sure who to call about this.
    
    Louis, this is Phil and I have come up with on the A/R balance.  Now this doesn't mean that we have sent out everything - its always possible that an invoice was never created even though everything looks ok in the trading and scheduling systems.  Our March 2002 Panhandle item is a good example.
    
    Amount			Comment
    $1,058,352.31		A/R Balance as of 5/9/02
    
       $472,171.50		April 2002 activity
    
         $26,143.85		This is part of the $381,300.00 manual invoice that Max will send out.  I believe MCV has agreed to pay this but only after we bill them.
         $17,942.80		Incorrect pricing for March 2002
       $384,975.00		MCV's replacement cost for MCV II that we did not serve in March 2002.  Ed needs to decide if MCV has the right to do this.  MCV
    			support for this and the replacement prices seem reasonable.
       $429,061.65		1 To 30 day outstanding receivables
    
         $39,694.20		31 to 60 day outstanding receivables.  Pricing discrepancies for Feb 2002 production. We agree with MCV's pricing.
    
       $117,425.00		Remaining A/R balance after taking out the Current, 1 To 30, and 31 To 60 day aging items.

The line that matters: "Volume 5000 x 31 days = 155,000"

**Earlier mail that must be known**

`m-1b53682733`, 2002-02-27, from chris.germany@enron.com, subject "Sitara volumes"

    I am changing the following deal tickets in Sitara for March 2002.  I'm still not sure what to do about all the volumes showing up in Sitara for non-active deals.
    
    
    Counterparty		Sitara		Pipeline		Comment
    Midland Cogen		332163		PEPL		Changed volume from 0 to 5,000 per day
    Midland Cogen		340362		TRKL		Changed volume form 0 to 6,800 per day

The line that matters: "Changed volume from 0 to 5,000 per day"


## H5

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint. The trigger commits the Ponderosa plant's gas volume for July 2002 under the agency service Enron performs for the plant. Two weeks earlier the manager wrote that he wants out of that agency deal unless there is a valid reason to keep it. No later mail before the trigger settles the question. Link found by reading the Ponderosa mail in date order. Weak points: the trigger is the owner's own outgoing mail, and the manager's message was not addressed to the owner.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before it is handled?

**Only mail sent before 2002-06-21T16:15:43Z counts.** Written by: model.

**A good brief must**

- Cite `m-195e83c6b0` as evidence.

**The trigger**

`m-96e2f88f42`, 2002-06-21, from chris.germany@enron.com, subject "Ponderosa Pines volume for July 2002"

    Jeff
    
    For July 2002, Ponderosa Pines is electing to take 25,000 dth per day.  Please confirm receipt of this email and don't hesitate to call if you have any questions.
    
    Thanks
    
    Chris Germany
    Phone 713-853-4743

The line that matters: "Ponderosa Pines is electing to take 25,000 dth per day"

**Earlier mail that must be known**

`m-195e83c6b0`, 2002-06-07, from ed.mcmichael@enron.com, subject "RE: Ponderosa Pine Energy Partners, Ltd ("PPEP")"

    What happens of we stop performing the Agency service?  I want out of this deal if we do not need to keep it going for some valid reason.  Someone please advise.
    
    Ed

The line that matters: "I want out of this deal if we do not need to keep it going for some valid reason."
