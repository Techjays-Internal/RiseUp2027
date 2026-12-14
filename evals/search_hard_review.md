# Search-hard cases: review sheet

Written by `spikes/retrieval/check_cases.py --sheet` from `evals/search_hard.jsonl`. Do not edit by hand.

A model picked these cases. Each one claims: to handle the trigger, the earlier message must be known, and neither plain search finds it from the trigger's own words (rank above 50 in both).

For each case, read the trigger and the earlier message, then mark one box. Reject a case if the earlier message is not really needed.


## H1

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Standing decision. The trigger says Midland Cogen (MCV) wants its gas back after pipeline work. Four weeks earlier, in the thread 'Midland Cogeneration for May 2002', the manager decided that only the MCV 1 deal (6,800 dth per day) is served and the MCV 2 deal is not. Going 'back' must stay inside that decision. The trigger names neither deal. Link found by reading the Midland mail in date order. Weak point: by keyword the three messages rank 58 to 84, just outside the top 50.

**The trigger**

`m-818f7b84b1`, 2002-05-20, from robin.barbe@enron.com, subject "trunkline and city of tallahassee"

    the city of tallahassee took zero swing over the weekend and will be taking zero for tomorrow 5/21.
    
    	the trunkline work is over and  mcv wants the gas back for tomorrow.  i spoke with jim at reliant and
    	they will go back to pre-maintenance noms for tomorrow.
    
    	phil,
    
    	i will look at the numbers but given the fact that city of tall took zero over the weekend and zero for tomorrow,
    	i don't expect to need a cash request for this week.  i'll let you know if we do.
    
    	robin

**Earlier message that must be known** (keyword rank 65, cosine rank 213)

`m-ede411130e`, 2002-04-23, from ed.mcmichael@enron.com, subject "RE: Midland Cogeneration for May 2002"

    Chris,
    Thanks for the information.  We will supply MCV 1.  We will NOT supply MCV 2.  Please forward notices to Kay Mann and the file.
    Ed

The line that matters: "We will NOT supply MCV 2."

**Earlier message that must be known** (keyword rank 58, cosine rank 223)

`m-844e1c4f3d`, 2002-04-23, from ed.mcmichael@enron.com, subject "RE: Midland Cogeneration for May 2002"

    Chris Germany will make that call.

The line that matters: "We will NOT supply MCV 2."

**Earlier message that must be known** (keyword rank 84, cosine rank 575)

`m-8df3a01461`, 2002-04-23, from chris.germany@enron.com, subject "RE: Midland Cogeneration for May 2002"

    Just faxed them.

The line that matters: "We will NOT supply MCV 2."


## H2

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Earlier record. The trigger says nobody on the commercial side knew that National Fuel had moved in court in December 2001 to end its transport agreements. Two weeks earlier the owner wrote, in a thread about note-taking ('Pipeline Note ideas'), that he holds letters from National Fuel ending service for lack of credit, received in November and December 2001, and where the scans are filed. That answers part of the trigger's question. Link found by reading the National Fuel mail in date order. Left out on purpose: the recall of contract B00693-038181 (m-ef4e93d60c) also matters, but a reply that quotes it ranks 25 by keyword, so that fact is not search-hard.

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

**Earlier message that must be known** (keyword rank 225, cosine rank 1534)

`m-c32e04c0ae`, 2002-05-07, from chris.germany@enron.com, subject "RE: Pipeline Note ideas"

    Just another quick interesting note:  I have letters from Duke, Dominion, and National Fuel where these pipelines were terminating our service due to lack of credit.  All of these letters were received back in Nov and Dec of 2001.  I gave them to Daniel to scan and the files are now in the appropriate pipeline directories.  However, since these are scanned, they are "pdf" files and not "doc" files.  I use Adobe Acrobat to access these files.  So just keep it in mind that there may be other documents besides word and excel files.

The line that matters: "I have letters from Duke, Dominion, and National Fuel where these pipelines were terminating our service due to lack of credit."


## H3

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Earlier record. The trigger gives accounting's figure for the Dominion (formerly CNG) storage: 667,925 Dth. Three weeks earlier the owner's own notes on Dominion's court package say that it holds no information on the large storage contract or its balance, and describe the smaller NYSEG contract 531280 that the trigger's quoted chain names. The new figure has to be read against those notes. Link: the shared contract number 531280 (figure link), which sits only in the trigger's quoted part.

**The trigger**

`m-cfd2d799ef`, 2002-05-28, from l..driscoll-ernest@enron.com, subject "FW: CNGP Storage"

    Ruth:  Attached is the worksheet from accounting showing the estimated value of our DTI (formily CNG) storage to be $4.36 Dth and a balance of 667,925 Dth.  If you have any questions or need additional information please let me know.  Thanks!  md

**Earlier message that must be known** (keyword rank 477, cosine rank 232)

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

**Earlier message that must be known** (keyword rank 93, cosine rank 1667)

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

**The trigger**

`m-96e2f88f42`, 2002-06-21, from chris.germany@enron.com, subject "Ponderosa Pines volume for July 2002"

    Jeff
    
    For July 2002, Ponderosa Pines is electing to take 25,000 dth per day.  Please confirm receipt of this email and don't hesitate to call if you have any questions.
    
    Thanks
    
    Chris Germany
    Phone 713-853-4743

**Earlier message that must be known** (keyword rank 195, cosine rank 75)

`m-195e83c6b0`, 2002-06-07, from ed.mcmichael@enron.com, subject "RE: Ponderosa Pine Energy Partners, Ltd ("PPEP")"

    What happens of we stop performing the Agency service?  I want out of this deal if we do not need to keep it going for some valid reason.  Someone please advise.
    
    Ed

The line that matters: "I want out of this deal if we do not need to keep it going for some valid reason."
