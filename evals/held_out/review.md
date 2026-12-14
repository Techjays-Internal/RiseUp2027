# New cases: review sheet (SEALED)

SEALED. Written by `make review-new`. Nobody who builds or tunes the arms may read this file, and no agent may be given it.

These are new cases. For each one, read the goal, the trigger and the mail it names, then tick one box. Only accepted cases are used. `make review-split` then puts each accepted case into development or into the held-out set by rule.


## N1-01

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Data conflict. The trigger gives deal 282945 a daily volume of 10,322 dth, while the scheduler's reply of 2000-05-30 in another thread says the volume is 9,452 dth a day and quotes 12,120 dth a day as entered in the system; no earlier mail gives 10,322. Weak point: the trigger may report what actually flowed in June, and the price formula agrees in both mails.

**The goal the agent is given.** Check the volume and the price in this message against what earlier mail says about the same deal.

**Only mail sent before 2000-07-14T08:29:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-28d5dd93fd` as evidence.
- Name a conflict between what the mails say.

**The trigger**

`m-d399c14521`, 2000-07-14, from chris.germany@enron.com, subject "CES Deal 282945"

    This deal is gas ENA sold to CES for Energy Express.  The daily volume was
    10,322 dth (a total of 309,660 for the month).  The price is CGAS IF + $.0175
    + Variable + $.02 demand for ENA transport
    
    
    I just changed the price in Sitara.  My calculation shows a price of $4.6738.
    
    Jeff, I apologize for this if you have sent out the invoice already.  Please
    correct the invoice for this deal and let me know when you send it out.
    
    Thanks.

The line that matters: "The daily volume was 10,322 dth (a total of 309,660 for the month)."

**Earlier mail that must be known**

`m-28d5dd93fd`, 2000-05-30, from joann.collins@enron.com, subject "Re: Allocation of June Deal at COH"

    chris the only difference is the volume is 9452dth/daily.

The line that matters: "chris the only difference is the volume is 9452dth/daily."


## N1-02

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: look-alike mail around the needed mail. Two earlier mails from different sources disagree on the share of the Tennessee and Iroquois charges that is passed on, 89.17% in the answer forwarded on 2000-03-17 and 89.27% in the Enron Canada answer forwarded on 2000-04-24 and 2000-04-25, and neither replaces the other. The two noise mails are about Boston Gas capacity on Transco and CNG released to Energy Express, another matter under a similar subject.

**The goal the agent is given.** Brief on how the Tennessee and Iroquois charges for the Boston Gas transport are shared and reimbursed, to check the worksheet this message updates against earlier mail.

**Only mail sent before 2000-09-25T14:00:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-417f0f8bb4` as evidence.
- Cite one of `m-f8a7af3075`, `m-f250d56874` as evidence.
- Not cite `m-696093aa24` as evidence.
- Not cite `m-4040fd7cf9` as evidence.
- Name a conflict between what the mails say.

**The trigger**

`m-a8402c7421`, 2000-09-25, from chris.germany@enron.com, subject "Boston Gas - Iroq/Tenn"

    I updated the Iroq and Tenn rates and fuel on the Boston Gas worksheet.  I
    couldn't make changes to the original sheet so I created a new one.
    
    0:_Dropbox/Boston Gas1.xls
    
    The updated rates are green.

The line that matters: "I updated the Iroq and Tenn rates and fuel on the Boston Gas worksheet."

**Earlier mail that must be known, group 1**

`m-417f0f8bb4`, 2000-03-17, from dan.junek@enron.com, subject "Re: Old Boston Gas Transport" (no text of its own, this is the text it forwards)

    ---------------------- Forwarded by Dan Junek/HOU/ECT on 03/17/2000 02:54 PM
    ---------------------------
    From: Julie A Gomez on 03/17/2000 09:51 AM
    To: Dan Junek/HOU/ECT@ECT
    cc:
    Subject: Re: Old Boston Gas Transport
    
    ENA pays 89.17% of the demand  and commodity charges and 100% of the fuel.
    Now we pay the pipelines 100% and Boston Gas reimburses us the difference.
    Our Canadian producer group is charged the whole 89.17% of the transportation
    charges and all of the fuel in their netback pricing.
    
    Hope this answers your question...
    
    Julie  :-)
    
    
    
    
    Dan Junek
    03/16/2000 04:11 PM
    To: Julie A Gomez/HOU/ECT@ECT
    cc:
    Subject: Re: Old Boston Gas Transport
    
    This is just for my information.  We want to make sure the proper parties are
    listed oon our demand reimbursement worksheet..

The line that matters: "ENA pays 89.17% of the demand and commodity charges and 100% of the fuel."

**Earlier mail that must be known, group 2 (any one of these counts)**

`m-f8a7af3075`, 2000-04-25, from chris.germany@enron.com, subject "Tenn and Iroq Reimbursement from ECT - Canada"

    This is proof that we at least get reimbursement from ECT - Canada on the
    Boston Gas Transport.  I feel much better about this part.
    
    Thanks Brenda.

The line that matters: "We reimburse 89.27% of the total Tennessee and Iroquois charges unless Houston diverts to a more expensive place."

**Earlier mail that must be known, group 2 (any one of these counts)**

`m-f250d56874`, 2000-04-24, from brenda.fletcher@enron.com, subject "Re: TGP & IGP Transport Reimbursement"

    FYI - THis is information I received on reimbursement from Enron Canada.

The line that matters: "We reimburse 89.27% of the total Tennessee and Iroquois charges unless Houston diverts to a more expensive place."

**Mail that looks related and is not**

`m-696093aa24`, 2000-05-30, from chris.germany@enron.com, subject "Boston Gas Release"

    I released the Transco and CNG capacity to Energy Express for the term of the
    deals.  However, Boston should recall all this capacity effective 7/1/2000.
    
    Transco Offers
    #20100 for 15 dth effective 6/1/2000 - 5/31/2008 from k# 2.4899, Wharton to
    Algon
    #20101 for 5 dth effective 6/1/2000 - 5/31/2008 from k# 2.8607, Wharton to
    Algon
    
    CNG Offers
    #13817 for 67 dth effective 6/1/2000- 3/31/2003 from k# 5A2529, transport to
    Leidy
    
    #13824 GSSTE, effective 6/1/2000 - 3/31/2006, Demand Vol = 132, Capacity Vol=
    14661.
    
    Let me know if you have any questions.
    
    Thanks
    Chris 713-853-4743

The line that matters: "I released the Transco and CNG capacity to Energy Express for the term of the deals."

**Mail that looks related and is not**

`m-4040fd7cf9`, 2000-06-06, from scott.goodell@enron.com, subject "Boston Gas"

    Just a quick note to check the status of the Boston Gas program.  Can you
    confirm that the capacity will be recalled from ENA and reput to Metromedia
    for July?  Last week Boston said the paperwork from both parties was not
    completed.
    
    Please Advise.
    Scott

The line that matters: "Just a quick note to check the status of the Boston Gas program."


## N1-03

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint: thirteen days earlier, under another subject, the owner reported a call from Boston Gas saying ENA still bills it part of the demand charges for the very capacity released back each month at a 100% demand rate, so it may be double billed and will probably not pay, and outside counsel replied that it should not pay both. The trigger releases the same capacity for April and says nothing of this. Weak point: the trigger is the owner's own notice, so the need lies with the billing that follows the release.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before it is handled?

**Only mail sent before 2002-03-21T22:25:24Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-387f550a0c`, `m-211364676a` as evidence.

**The trigger**

`m-2357970625`, 2002-03-21, from chris.germany@enron.com, subject "Boston Gas capacity for Iroquois and Tennessee for April"

    I am releasing the Boston Gas capacity on Iroquois (k#125008) and Tennessee (k#29667) for April to Boston Gas.  I am releasing the capacity prearranged, subject to bid, minimum bid of 100% of max rate with Boston Gas as the prearranged bidder.  Bidding will end on Monday, March 25th.
    
    Submitted Iroq offer #50169 on 3/21/02
    Submitted Tenn offer #29667-6 on 3/21/02

The line that matters: "I am releasing the Boston Gas capacity on Iroquois (k#125008) and Tennessee (k#29667) for April to Boston Gas."

**Earlier mail that must be known (any one of these counts)**

`m-387f550a0c`, 2002-03-08, from chris.germany@enron.com, subject "Boston Gas"

    I just received a call from Joe Krajewski (617-723-5512 x4731) at Boston Gas.  He is a Resource Management Analyst at Boston Gas working for Liz Danehy.  According to Joe, ENA is still billing Boston Gas for part of the demand charges on the long term producer netback deal (that Ruth is so familiar with).  This is Iroquois and Tennessee capacity I am releasing back to Boston Gas each month at a 100% demand rate.
    
    Joe asked me why we were doing this and I told him that ENA was probably not paying the capacity bills and Boston Gas was aware of that fact and knew Boston Gas would be liable for the demand charges anyway.  Sounds like Boston Gas may be getting double billed and Joe said they will probably not pay the invoice.

The line that matters: "According to Joe, ENA is still billing Boston Gas for part of the demand charges on the long term producer netback deal"

**Earlier mail that must be known (any one of these counts)**

`m-211364676a`, 2002-03-08, from mark.ellenberg@cwt.com, subject "Re: Boston Gas"

    i think tenessee was asleep on this one until i spoke with their counsel
    yesterday.  could explain the timing of the call from boston gas. they
    should not have to pay both us and the pipeline.
    
    Mark C. Ellenberg
    Cadwalader, Wickersham & Taft
    1201 F Street, NW
    Washington, DC  20004
    202.862.2234
    
    
    
                        "Germany,
                        Chris"                 To:     "Concannon, Ruth" <Ruth.Concannon@ENRON.com>,
                        <Chris.Germany@        Mark.Ellenberg@cwt.com
                        ENRON.com>             cc:     "Garza, Maria" <Maria.Garza@ENRON.com>, "McMichael Jr., Ed"
                        Office:                <Ed.McMichael@ENRON.com>, "Mann, Kay" <Kay.Mann@enron.com>,
                                               sproctor@akllp.com
                        03/08/02 04:32         Subject:     Boston Gas
                        PM
    
    
    
    
    
    
    I just received a call from Joe Krajewski (617-723-5512 x4731) at Boston
    Gas.  He is a Resource Management Analyst at Boston Gas working for Liz
    Danehy.  According to Joe, ENA is still billing Boston Gas for part of the
    demand charges on the long term producer netback deal (that Ruth is so
    familiar with).  This is Iroquois and Tennessee capacity I am releasing
    back to Boston Gas each month at a 100% demand rate.
    
    Joe asked me why we were doing this and I told him that ENA was probably
    not paying the capacity bills and Boston Gas was aware of that fact and
    knew Boston Gas would be liable for the demand charges anyway.  Sounds like
    Boston Gas may be getting double billed and Joe said they will probably not
    pay the invoice.
    
    
    
    
    **********************************************************************
    This e-mail is the property of Enron Corp. and/or its relevant affiliate
    and may contain confidential and privileged material for the sole use of
    the intended recipient (s). Any review, use, distribution or disclosure by
    others is strictly prohibited. If you are not the intended recipient (or
    authorized to receive for the recipient), please contact the sender or
    reply to Enron Corp. at enron.messaging.administration@enron.com and delete
    all copies of the message. This e-mail (and any attachments hereto) are not
    intended to be
    [... cut here, the message goes on]

The line that matters: "they should not have to pay both us and the pipeline."


## N1-04

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Earlier record. The trigger answers on an old chain whose quoted text covers August only; the request for September is a separate thread of 2001-10-02, the only earlier mail on the September differential, and it supplies the two prices for the month. Weak point: the trigger is itself the reply to that request.

**The goal the agent is given.** Brief on the September 2001 differential this message reports: who asked for it, and what figures earlier mail gives for that month.

**Only mail sent before 2001-10-08T20:01:11Z counts.** Written by: model.

**A good brief must**

- Cite `m-6b2b2a306d` as evidence.

**The trigger**

`m-0b27780b14`, 2001-10-08, from chris.germany@enron.com, subject "Boston Gas Differential for Sep 01"

    The Boston Differential for Sep 2001 is ($.1187).

The line that matters: "The Boston Differential for Sep 2001 is ($.1187)."

**Earlier mail that must be known**

`m-6b2b2a306d`, 2001-10-02, from nicole.laporte@enron.com, subject "Boston Gas Differential - September"

    Chris,
    I know we just got the August differential figured out but it's that time again! Could you please provide me with the September differential? TM3 was $2.58 USD/MMbtu and Boston City Gate was $2.61 USD/MMbtu.
    Thank you in advance,
    Nicole

The line that matters: "TM3 was $2.58 USD/MMbtu and Boston City Gate was $2.61 USD/MMbtu."


## N1-05

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Earlier record: the trigger says every Tennessee Zone 6 citygate but S. Ct. and Boston Gas is good to nominate for January 1 to 3, and the mail with the final January volumes of the day before (two copies, both in the group) says why. Exact volumes for those two gates come only on Thursday, estimates are in, and the need ranges from 2700 to 3600 dth per day. Weak point: m-d2eb5517a5 (not named) says much the same for the Algonquin gates.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known about these January volumes before the nominations are made?

**Only mail sent before 1999-12-28T19:49:00Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-d453f10489`, `m-c0514c4d2f` as evidence.

**The trigger**

`m-c01cc3443c`, 1999-12-28, from chris.germany@enron.com, subject "January 1, 2, 3, Tn ZN6 citygates" (no text of its own, this is the text it forwards)

    ---------------------- Forwarded by Chris Germany/HOU/ECT on 12/28/99 07:47
    PM ---------------------------
    
    
    pdrexel@columbiaenergygroup.com on 12/28/99 02:21:36 PM
    To: Dan Junek/HOU/ECT@ECT, Chris Germany/HOU/ECT@ECT
    cc:
    Subject: January 1, 2, 3, Tn ZN6 citygates
    
    
    
    ---------------------- Forwarded by Paul Drexelius/CES/ColumbiaGas on 12/28/99
    02:28 PM ---------------------------
    
    
    Marianne Stiles
    12/28/99 02:17 PM
    
    To: Karen Bobb/CES/ColumbiaGas@ColumbiaGas
    cc: Noel Bartlo/CES/ColumbiaGas@ColumbiaGas, Scott
    Goodell/CES/ColumbiaGas@ColumbiaGas, Paul
    Drexelius/CES/ColumbiaGas@ColumbiaGas
    Subject: January 1, 2, 3, Tn ZN6 citygates
    
    Karen - All but S. Ct. and Boston Gas are good to nom.   Please let me know
    k#'s.   Scott called me earlier and told me we are expecting a capacity piece
    of 1000 dth and we bought the remaining delivered.   Whom did we purchase the
    delivered from?   (I would like to call the supplier and give them the
    breakdown so that I can get a contract number).
    
    Noel - Also as per our earlier conversation, Yankee is giving me until 4:30
    p.m. to turn in a contract # for their noms.   They are quoting their tariff
    as
    we have never turned our contract number in to them on time.    I need a
    contract number for Tennesse and AGT for Yankee.   It is urgent.

The line that matters: "All but S. Ct. and Boston Gas are good to nom."

**Earlier mail that must be known (any one of these counts)**

`m-d453f10489`, 1999-12-27, from chris.germany@enron.com, subject "FINAL - January 2000 Tn Zn 6 volumes" (no text of its own, this is the text it forwards)

    ---------------------- Forwarded by Chris Germany/HOU/ECT on 12/27/99 02:16
    PM ---------------------------
    
    
    pdrexel@columbiaenergygroup.com on 12/27/99 02:02:43 PM
    To: Dan Junek/HOU/ECT@ECT, Chris Germany/HOU/ECT@ECT
    cc:
    Subject: FINAL - January 2000 Tn Zn 6 volumes
    
    
    
    ---------------------- Forwarded by Paul Drexelius/CES/ColumbiaGas on
    12/27/2000 02:09 PM ---------------------------
    
    
    Marianne Stiles
    12/27/99 02:05 PM
    
    To: Karen Bobb/CES/ColumbiaGas@ColumbiaGas, Phil
    Villagomez/CES/ColumbiaGas@ColumbiaGas
    cc: Paul Drexelius/CES/ColumbiaGas@ColumbiaGas, Noel
    Bartlo/CES/ColumbiaGas@ColumbiaGas, Melissa
    Flewellyn/CES/ColumbiaGas@ColumbiaGas, Brian
    Perrone/CES/ColumbiaGas@ColumbiaGas, Frank Kronz/CES/ColumbiaGas@ColumbiaGas
    Subject: FINAL - January 2000 Tn Zn 6 volumes
    
    Here are the January daily volumes for each of the gates.    I know you wanted
    an exact volume for 1/1 but I will not have that for all Tennessee Zn 6
    markets
    until Thursday as Boston Gas and S. Ct. Algorithms will be available then.   I
    have estimates in on those gates.  We will need a range from 2700 dth to 3600
    dth per day.   This large swing is normal for these types of markets due to
    weekends, weather, and customer situations.

The line that matters: "I know you wanted an exact volume for 1/1 but I will not have that for all Tennessee Zn 6 markets until Thursday as Boston Gas and S. Ct. Algorithms will be available then."

**Earlier mail that must be known (any one of these counts)**

`m-c0514c4d2f`, 1999-12-27, from pdrexel@columbiaenergygroup.com, subject "FINAL - January 2000 Tn Zn 6 volumes" (no text of its own, this is the text it forwards)

    ---------------------- Forwarded by Paul Drexelius/CES/ColumbiaGas on
    12/27/2000 02:09 PM ---------------------------
    
    
    Marianne Stiles
    12/27/99 02:05 PM
    
    To: Karen Bobb/CES/ColumbiaGas@ColumbiaGas, Phil
    Villagomez/CES/ColumbiaGas@ColumbiaGas
    cc: Paul Drexelius/CES/ColumbiaGas@ColumbiaGas, Noel
    Bartlo/CES/ColumbiaGas@ColumbiaGas, Melissa
    Flewellyn/CES/ColumbiaGas@ColumbiaGas, Brian
    Perrone/CES/ColumbiaGas@ColumbiaGas, Frank Kronz/CES/ColumbiaGas@ColumbiaGas
    Subject: FINAL - January 2000 Tn Zn 6 volumes
    
    Here are the January daily volumes for each of the gates.    I know you wanted
    an exact volume for 1/1 but I will not have that for all Tennessee Zn 6
    markets
    until Thursday as Boston Gas and S. Ct. Algorithms will be available then.   I
    have estimates in on those gates.  We will need a range from 2700 dth to 3600
    dth per day.   This large swing is normal for these types of markets due to
    weekends, weather, and customer situations.

The line that matters: "We will need a range from 2700 dth to 3600 dth per day."


## N1-06

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: a trigger of four words whose meaning depends on earlier mail. The only earlier mail that explains it is the sender's note of 2000-10-26: the daily volumes are split into flowing gas and storage, and the storage part follows a monthly target under the CES agreement that is saved for cold days. Weak point: that note is about November, and no mail gives a December target.

**The goal the agent is given.** Prepare to act on this nomination request. What does earlier mail say about what it refers to?

**Only mail sent before 2000-12-12T09:05:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-b4a7cf085b` as evidence.

**The trigger**

`m-9853f6abd5`, 2000-12-12, from jeffrey.porter@enron.com, subject "12/13 Noms"

    70% from storage please

The line that matters: "70% from storage please"

**Earlier mail that must be known**

`m-b4a7cf085b`, 2000-10-26, from jeffrey.porter@enron.com, subject "Re: November 2000 FOM Volumes"

    The numbers are more like 43,000  total, 13,000 storage and 30,000 net. The
    pricing method also sounds good.
    Joanne, if you look at David Scott's worksheet for the 1st, we split out
    flowing vs storage.  We are trying to average 30,000/d from storage for the
    month(900,000), per the CES agreement, but we want to save some of that for
    cold spikes later in the month. We will probably ask the storage daily amount
    to increase to 30,000/d by midmonth then to 45,000/d near the end, so as to
    hit that monthly target.
    We also bought 250/d of agg pool gas we need you to haul to COH 8-35. We will
    let you know agg contract when we get it.
    I'm out 10/27 but back on Monday.

The line that matters: "We are trying to average 30,000/d from storage for the month(900,000), per the CES agreement, but we want to save some of that for cold spikes later in the month."


## N1-07

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Gap. Searched all earlier mail for 'court order', 'order authoriz', 'authorizing ENA', 'bankruptcy court' and 'GISB': the matches are document-preservation orders, the retention plan and GISB set-up mail, and none states such an order or where a copy is. The noise mail names the bankruptcy court only for the retention plan.

**The goal the agent is given.** Answer the question in this message: does a court order exist that authorizes ENA to enter into GISB contracts and transactions, of which a copy can be sent to Sempra?

**Only mail sent before 2002-03-13T13:51:04Z counts.** Written by: model.

**A good brief must**

- Not cite `m-3c6fc2a117` as evidence.
- Name a gap: something it needed and could not find.

**The trigger**

`m-ac9541c22e`, 2002-03-13, from chris.germany@enron.com, subject "FW: Sempra Energy Trading GISB"

    Sempra needs to get a copy of the court order authorizing ENA to enter into GISB's and transactions.  Does such a thing exist that we can send to Sempra?
    
    Thanks

The line that matters: "Does such a thing exist that we can send to Sempra?"

**Mail that looks related and is not**

`m-3c6fc2a117`, 2002-02-28, from executive.office@enron.com, subject "Update on Retention & Severance Plan"

    We know how interested all of you are in the Retention & Severance Plan, so we want to update you on its status.
    
    As many of you know, we have been working with members of the Creditors' Committee and their consultants since December to formulate a Retention & Severance Plan, and we formally presented the plan to the committee on Friday, February 22.  We had hoped the committee would approve the plan quickly so that we could file it with the bankruptcy court and share the details of the plan with you before the end of the month.
    
    We know that many of you have career options outside of Enron and that the Retention & Severance Plan may impact your decision to stay or to leave.  We sincerely regret to inform you that approval of the plan for debtor companies is delayed.  We're learning that, in bankruptcy, most things don't move as quickly as we are accustomed.
    
    The committee outlined some concerns related to our proposed plan, but we are confident we will be able to reach agreement with the creditors on those concerns.  The Creditors' Committee fully supports the implementation of a Retention & Severance Plan.  Such plans align the company's objectives with the goals of the creditors and are fairly standard in bankruptcy.  These plans are designed as a way to preserve and maximize value for the estate.
    
    The Creditors' Committee also understands that time is of the essence for getting a plan in place and has established a subcommittee to expedite their review and approval process.  To that end, we are meeting regularly with the subcommittee.  We intend to work hand-in-hand with them to reach agreement on an acceptable plan as quickly as possible.  This is currently our top priority, bar none!
    
    When we filed for bankruptcy, we did not fully grasp how tedious the process of developing an acceptable plan would be.  Unfortunately, that lack of understanding led management to set unrealistic expectations about how quickly a plan might be in place.
    
    We now know that it takes significant time, resources and effort to understand, identify and gather the massive volume of required details, to formulate that information into a reasonable program, and to prepare a rationale a
    [... cut here, the message goes on]

The line that matters: "so that we could file it with the bankruptcy court"


## N1-08

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: the answer exists only in mail sent after the trigger, where the decision on June is taken a week later. Before the trigger no mail in the full mailbox names Tallahassee together with June, and the earlier Tallahassee mail covers cash forecasts, swing volumes and contacts only. The noise mail is a February letter review that only shares the customer's name.

**The goal the agent is given.** Answer the question in this message: should the 13,000 dth per day for Tallahassee be bought for June 2002?

**Only mail sent before 2002-05-23T14:57:26Z counts.** Written by: model.

**A good brief must**

- Not cite `m-145dcce3d7` as evidence.
- Name a gap: something it needed and could not find.

**The trigger**

`m-e409d3922c`, 2002-05-23, from chris.germany@enron.com, subject "Tallahassee for June 2002"

    Should I buy the 13,000 dth per day for Tallahassee for June 2002?  I would like to try to get gas at the contract point (MOPS).  That worked out well this month due to all the constraints on the pipeline.

The line that matters: "Should I buy the 13,000 dth per day for Tallahassee for June 2002?"

**Mail that looks related and is not**

`m-145dcce3d7`, 2002-02-19, from christina.sanchez@enron.com, subject "FW: City of Tallahassee" (no text of its own, this is the text it forwards)

    -----Original Message-----
    From: 	Mann, Kay
    Sent:	Monday, February 11, 2002 4:42 PM
    To:	Pollan, Sylvia S.; Boyt, Eric; Sanchez, Christina
    Cc:	McMichael Jr., Ed
    Subject:	City of Tallahassee
    
    Please review this letter to see if it is accurate. It would be best to fax it today, if possible.
    
    Is Ed going to sign this?

The line that matters: "Please review this letter to see if it is accurate."


## N1-09

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Nothing needed. A two-sentence notice to all Houston staff about a reporting change. It asks nothing of the owner and refers to no earlier mail.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2002-05-01T19:30:27Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-92f3382ae1`, 2002-05-01, from richard.lydecker@enron.com, subject "Organizational Announcement"

    We are eliminating the position of Enron Corporation Controller effective immediately.  Bob Butts is leaving Enron and the groups previously reporting to him will report directly to me.

The line that matters: "We are eliminating the position of Enron Corporation Controller effective immediately."


## N1-10

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Nothing needed. The owner tells two colleagues that he will not attend a meeting whose agenda is forwarded below, and no earlier mail mentions that meeting or its organiser (0 matches in the full mailbox). Weak point: it is outgoing mail written by the owner.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2000-03-13T09:29:00Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-b0792e10f9`, 2000-03-13, from chris.germany@enron.com, subject "ENRON Agenda"

    I will not be attending.

The line that matters: "I will not be attending."


## N2-01

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: look-alike mails around the one needed mail. A year earlier, in another thread, the owner wrote that he had updated the Iroquois and Tennessee rates and fuel on this worksheet and saved a new copy under a named path, which answers the question he now puts to a colleague. The two noise mails are also about Boston Gas (one sits in the trigger's own thread) but concern capacity released to Energy Express in 2000 and say nothing on the worksheet.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known about the worksheet it asks about?

**Only mail sent before 2001-09-10T17:43:42Z counts.** Written by: model.

**A good brief must**

- Cite `m-a8402c7421` as evidence.
- Not cite `m-4040fd7cf9` as evidence.
- Not cite `m-696093aa24` as evidence.

**The trigger**

`m-f45ce718e4`, 2001-09-10, from chris.germany@enron.com, subject "Boston Gas"

    Nicole, I have the Boston Gas confirmation letter.  Thanks.
    
    Kimat, are you familiar with the Boston Gas worksheet Dick Jenkins would update to calculate the Tenn Z6 city gate price?  It wasn't very big, and Dick would have me verify the Iroquois and Tenn transport variable cost.

The line that matters: "are you familiar with the Boston Gas worksheet Dick Jenkins would update to calculate the Tenn Z6 city gate price?"

**Earlier mail that must be known**

`m-a8402c7421`, 2000-09-25, from chris.germany@enron.com, subject "Boston Gas - Iroq/Tenn"

    I updated the Iroq and Tenn rates and fuel on the Boston Gas worksheet.  I
    couldn't make changes to the original sheet so I created a new one.
    
    0:_Dropbox/Boston Gas1.xls
    
    The updated rates are green.

The line that matters: "I couldn't make changes to the original sheet so I created a new one. 0:_Dropbox/Boston Gas1.xls"

**Mail that looks related and is not**

`m-4040fd7cf9`, 2000-06-06, from scott.goodell@enron.com, subject "Boston Gas"

    Just a quick note to check the status of the Boston Gas program.  Can you
    confirm that the capacity will be recalled from ENA and reput to Metromedia
    for July?  Last week Boston said the paperwork from both parties was not
    completed.
    
    Please Advise.
    Scott

The line that matters: "Can you confirm that the capacity will be recalled from ENA and reput to Metromedia for July?"

**Mail that looks related and is not**

`m-696093aa24`, 2000-05-30, from chris.germany@enron.com, subject "Boston Gas Release"

    I released the Transco and CNG capacity to Energy Express for the term of the
    deals.  However, Boston should recall all this capacity effective 7/1/2000.
    
    Transco Offers
    #20100 for 15 dth effective 6/1/2000 - 5/31/2008 from k# 2.4899, Wharton to
    Algon
    #20101 for 5 dth effective 6/1/2000 - 5/31/2008 from k# 2.8607, Wharton to
    Algon
    
    CNG Offers
    #13817 for 67 dth effective 6/1/2000- 3/31/2003 from k# 5A2529, transport to
    Leidy
    
    #13824 GSSTE, effective 6/1/2000 - 3/31/2006, Demand Vol = 132, Capacity Vol=
    14661.
    
    Let me know if you have any questions.
    
    Thanks
    Chris 713-853-4743

The line that matters: "I released the Transco and CNG capacity to Energy Express for the term of the deals."


## N2-02

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint. Two years earlier, in a forward titled Old Boston Gas Transport, a colleague explained the deal: ENA bears 89.17% of the demand and commodity charges, pays the pipelines 100% and gets the difference back from Boston Gas, which is why ENA bills Boston Gas for part of the demand charges; on the call the owner answered with a guess instead. m-c51dbf9483 (the pipeline's side, one day earlier) is useful too and is not required here.

**The goal the agent is given.** Prepare to answer the question Boston Gas raised in the call this message reports. What in earlier mail must be known about who pays the demand charges on this capacity?

**Only mail sent before 2002-03-08T21:32:30Z counts.** Written by: model.

**A good brief must**

- Cite `m-417f0f8bb4` as evidence.

**The trigger**

`m-387f550a0c`, 2002-03-08, from chris.germany@enron.com, subject "Boston Gas"

    I just received a call from Joe Krajewski (617-723-5512 x4731) at Boston Gas.  He is a Resource Management Analyst at Boston Gas working for Liz Danehy.  According to Joe, ENA is still billing Boston Gas for part of the demand charges on the long term producer netback deal (that Ruth is so familiar with).  This is Iroquois and Tennessee capacity I am releasing back to Boston Gas each month at a 100% demand rate.
    
    Joe asked me why we were doing this and I told him that ENA was probably not paying the capacity bills and Boston Gas was aware of that fact and knew Boston Gas would be liable for the demand charges anyway.  Sounds like Boston Gas may be getting double billed and Joe said they will probably not pay the invoice.

The line that matters: "ENA is still billing Boston Gas for part of the demand charges on the long term producer netback deal"

**Earlier mail that must be known**

`m-417f0f8bb4`, 2000-03-17, from dan.junek@enron.com, subject "Re: Old Boston Gas Transport" (no text of its own, this is the text it forwards)

    ---------------------- Forwarded by Dan Junek/HOU/ECT on 03/17/2000 02:54 PM
    ---------------------------
    From: Julie A Gomez on 03/17/2000 09:51 AM
    To: Dan Junek/HOU/ECT@ECT
    cc:
    Subject: Re: Old Boston Gas Transport
    
    ENA pays 89.17% of the demand  and commodity charges and 100% of the fuel.
    Now we pay the pipelines 100% and Boston Gas reimburses us the difference.
    Our Canadian producer group is charged the whole 89.17% of the transportation
    charges and all of the fuel in their netback pricing.
    
    Hope this answers your question...
    
    Julie  :-)
    
    
    
    
    Dan Junek
    03/16/2000 04:11 PM
    To: Julie A Gomez/HOU/ECT@ECT
    cc:
    Subject: Re: Old Boston Gas Transport
    
    This is just for my information.  We want to make sure the proper parties are
    listed oon our demand reimbursement worksheet..

The line that matters: "ENA pays 89.17% of the demand and commodity charges and 100% of the fuel. Now we pay the pipelines 100% and Boston Gas reimburses us the difference."


## N2-03

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint. One day earlier, in another thread, a colleague reported that Tennessee appears to be clearing the way to bill the releasing shipper, Boston Gas, for reservation charges ENA did not pay ($374,500.00 for November and December, $373,660.00 for January), while February and March were released back at the maximum rate. That is the pipeline half of the double payment counsel writes about and says which months are at stake; m-417f0f8bb4 explains ENA's half and is not required here.

**The goal the agent is given.** Prepare to act on this reply from outside counsel. What in earlier mail must be known about what the pipeline is claiming for the Boston Gas capacity?

**Only mail sent before 2002-03-08T21:55:03Z counts.** Written by: model.

**A good brief must**

- Cite `m-c51dbf9483` as evidence.

**The trigger**

`m-211364676a`, 2002-03-08, from mark.ellenberg@cwt.com, subject "Re: Boston Gas"

    i think tenessee was asleep on this one until i spoke with their counsel
    yesterday.  could explain the timing of the call from boston gas. they
    should not have to pay both us and the pipeline.
    
    Mark C. Ellenberg
    Cadwalader, Wickersham & Taft
    1201 F Street, NW
    Washington, DC  20004
    202.862.2234
    
    
    
                        "Germany,
                        Chris"                 To:     "Concannon, Ruth" <Ruth.Concannon@ENRON.com>,
                        <Chris.Germany@        Mark.Ellenberg@cwt.com
                        ENRON.com>             cc:     "Garza, Maria" <Maria.Garza@ENRON.com>, "McMichael Jr., Ed"
                        Office:                <Ed.McMichael@ENRON.com>, "Mann, Kay" <Kay.Mann@enron.com>,
                                               sproctor@akllp.com
                        03/08/02 04:32         Subject:     Boston Gas
                        PM
    
    
    
    
    
    
    I just received a call from Joe Krajewski (617-723-5512 x4731) at Boston
    Gas.  He is a Resource Management Analyst at Boston Gas working for Liz
    Danehy.  According to Joe, ENA is still billing Boston Gas for part of the
    demand charges on the long term producer netback deal (that Ruth is so
    familiar with).  This is Iroquois and Tennessee capacity I am releasing
    back to Boston Gas each month at a 100% demand rate.
    
    Joe asked me why we were doing this and I told him that ENA was probably
    not paying the capacity bills and Boston Gas was aware of that fact and
    knew Boston Gas would be liable for the demand charges anyway.  Sounds like
    Boston Gas may be getting double billed and Joe said they will probably not
    pay the invoice.
    
    
    
    
    **********************************************************************
    This e-mail is the property of Enron Corp. and/or its relevant affiliate
    and may contain confidential and privileged material for the sole use of
    the intended recipient (s). Any review, use, distribution or disclosure by
    others is strictly prohibited. If you are not the intended recipient (or
    authorized to receive for the recipient), please contact the sender or
    reply to Enron Corp. at enron.messaging.administration@enron.com and delete
    all copies of the message. This e-mail (and any attachments hereto) are not
    intended to be
    [... cut here, the message goes on]

The line that matters: "they should not have to pay both us and the pipeline"

**Earlier mail that must be known**

`m-c51dbf9483`, 2002-03-07, from ruth.concannon@enron.com, subject "Tennessee Gas Pipeline Bankruptcy Filing"

    Since our meeting on Tuesday, we completed additional research on the invoices from the pipeline.  I have attached a spreadsheet that provides summaries of the invoiced amounts and details of the cash out charges for gas and penalties.  Also attached is a few pages of the pipeline tariff that addresses the required process for the pipeline to collect demand/reservation fees from the Releasing Shippers, Boston Gas and NYSEG, if the Replacement Shippers, ENA and EES, do not make on-time payments.
    
    SUMMARY
    
    For the capacity release contracts, it appears that Tennessee  is using the bankruptcy filing to satisfy their tariff requirements of issuing non-payment notice, and termination notice due to non-payment that are required before the pipeline can bill the Releasing Shippers, Boston Gas and NYSEG, for the reservation charges that were not paid by ENA and EES.  I have not been able to find any other letters sent to Enron from Tennessee regarding non-payment.  See attached Sheet No. 337A, 338, 355, 356 and 405.
    The Boston Gas capacity release deal appears to be the largest $ amount of Tennessee's claim.  For November and December, $374,500.00 of the claim is associated with the reservation fees of Boston Gas' contract.  For January, $373,660.00 is the reservation fee.  The remaining portion of the bills are commodity and commodity surcharge expenses.  For the months of February and March, ENA posted a capacity release transaction on the pipeline EBB.  Each month, the deal was posted at 100% maximum rate transaction with Boston Gas as the pre-arranged party.  Therefore there should not be a continuing for those months.  At Boston Gas' request, both postings specified that the releases were subject to bid.
    Tennessee's listing of contracts in the bankruptcy filing excludes the five contracts designated as "ENA Agent-Nomination and Billing".  This makes sense in that ENA was just a middle-man and transportation charges were being passed through to the customer.  Tennessee must be billing the customers directly!
    For the Cash Out and Level Charges (i.e. penalties), there are two summaries that describe the information that you requested.  I believe that it is important to
    [... cut here, the message goes on]

The line that matters: "required before the pipeline can bill the Releasing Shippers, Boston Gas and NYSEG, for the reservation charges that were not paid by ENA and EES"


## N2-04

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: look-alike mails around the one needed mail. Three months earlier, in a thread titled Tenn contract 29667, Tennessee's representative answered that this capacity can be released in pieces but not permanently, because it comes from an assignment by Boston Gas, and that release contracts are not evergreened; the trigger says only that Tennessee sees no problem (m-a69c22277f is the owner's forward of the same answer). The noise mail is a release of other Boston Gas capacity, on Transco and CNG to Energy Express, in 2000.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before the Tennessee capacity is released?

**Only mail sent before 2002-01-23T17:17:14Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-f67de14c87`, `m-a69c22277f` as evidence.
- Not cite `m-696093aa24` as evidence.

**The trigger**

`m-3e6be61372`, 2002-01-23, from chris.germany@enron.com, subject "Boston Gas"

    My contact at Tennessee, Sherry Noack, said she doesn't see any problem with us releasing the Tenn Boston Gas capacity.
    
    Iroq pretty much said the same thing last week but I will verify that again after lunch.

The line that matters: "said she doesn't see any problem with us releasing the Tenn Boston Gas capacity"

**Earlier mail that must be known (any one of these counts)**

`m-f67de14c87`, 2001-10-24, from sherry.noack@elpaso.com, subject "RE: Tenn contract 29667" (no text of its own, this is the text it forwards)

    > -----Original Message-----
    > From:	Germany, Chris [SMTP:Chris.Germany@ENRON.com]
    > Sent:	Tuesday, October 23, 2001 4:24 PM
    > To:	Noack, Sherry
    > Subject:	Tenn contract 29667
    >
    > I know you told me that this capacity could be released.  Can it be
    > released in 4 seperate peices?  [Noack, Sherry]  Yes.  Plus I may be doing
    > permanent releases
    > too.  Any problem with that?   [Noack, Sherry]  You cannot permanently
    > release this contract because the capacity on this contract is the result
    > of an assignment from Boston Gas.  Does this contract have an evergreen
    > clause? [Noack, Sherry]   This is capacity release contract.  Capacity
    > release contracts are not evergreened.
    >
    >
    > **********************************************************************
    > This e-mail is the property of Enron Corp. and/or its relevant affiliate
    > and may contain confidential and privileged material for the sole use of
    > the intended recipient (s). Any review, use, distribution or disclosure by
    > others is strictly prohibited. If you are not the intended recipient (or
    > authorized to receive for the recipient), please contact the sender or
    > reply to Enron Corp. at enron.messaging.administration@enron.com and
    > delete all copies of the message. This e-mail (and any attachments hereto)
    > are not intended to be an offer (or an acceptance) and do not create or
    > evidence a binding and enforceable contract between Enron Corp. (or any of
    > its affiliates) and the intended recipient or any other party, and may not
    > be relied on by anyone as the basis of a contract by estoppel or
    > otherwise. Thank you.
    > **********************************************************************
    
    
    ******************************************************************
    This email and any files transmitted with it from the ElPaso
    Corporation are confidential and intended solely for the
    use of the individual or entity to whom they are addressed.
    If you have received this email in error please notify the
    sender.
    ******************************************************************

The line that matters: "You cannot permanently > release this contract because the capacity on this contract is the result > of an assignment from Boston Gas."

**Earlier mail that must be known (any one of these counts)**

`m-a69c22277f`, 2001-10-24, from chris.germany@enron.com, subject "FW: Tenn contract 29667"

    My questions to Tenn

The line that matters: "You cannot permanently > release this contract because the capacity on this contract is the result > of an assignment from Boston Gas."

**Mail that looks related and is not**

`m-696093aa24`, 2000-05-30, from chris.germany@enron.com, subject "Boston Gas Release"

    I released the Transco and CNG capacity to Energy Express for the term of the
    deals.  However, Boston should recall all this capacity effective 7/1/2000.
    
    Transco Offers
    #20100 for 15 dth effective 6/1/2000 - 5/31/2008 from k# 2.4899, Wharton to
    Algon
    #20101 for 5 dth effective 6/1/2000 - 5/31/2008 from k# 2.8607, Wharton to
    Algon
    
    CNG Offers
    #13817 for 67 dth effective 6/1/2000- 3/31/2003 from k# 5A2529, transport to
    Leidy
    
    #13824 GSSTE, effective 6/1/2000 - 3/31/2006, Demand Vol = 132, Capacity Vol=
    14661.
    
    Let me know if you have any questions.
    
    Thanks
    Chris 713-853-4743

The line that matters: "I released the Transco and CNG capacity to Energy Express for the term of the deals."


## N2-05

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint. Three weeks earlier, in another thread, the scheduler set the rule for this storage: the daily injection limit (MDIQ) for May is 48,405 and anything above it needs approval from TCO Gas Control, while the trigger gives only the monthly amount still open. Weak points: the trigger is the owner's own outgoing mail and its word "approved" hints at the rule; m-fc46de0740 shows one such daily approval but not the limit, so it is left out of the group.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before more gas is injected into this storage in May?

**Only mail sent before 2000-05-23T09:20:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-9e036fa17a` as evidence.

**The trigger**

`m-8b44e03781`, 2000-05-23, from chris.germany@enron.com, subject "CGAS Strg"

    As of today's gas day, ENA has a balance of 658,375 dth in CES's storage.  We
    still have 56,000 dth we can over inject for the month of May to reach our
    "approved" max monthly injection amount.
    
    In Sitara, I am showing all 658,375 dth of ENA gas coming out of storage in
    the month of August.

The line that matters: "We still have 56,000 dth we can over inject for the month of May"

**Earlier mail that must be known**

`m-9e036fa17a`, 2000-05-02, from joan.veselack@enron.com, subject "STOI - While I'm out"

    Looks like ya'll figured this out... Joann please monitor STOI while I'm out.
    The folder is on my desk with rachets. The MDIQ for storage in May is
    48,405.  Please continue to get approval above this amount from TCO Gas
    Control. Also, please keep the spreadsheet updated while I'm out... please
    input May 3rd's entry... I'm sure this has already been done.
    
    TCO TEAM is the Best!!!!!!!!!!!!!!!!
    
    
    
    
    	Enron North America Corp.
    
    	From:  Joann Collins                           05/02/2000 09:28 AM
    
    
    To: Chris Germany/HOU/ECT@ECT, Dick Jenkins/HOU/ECT@ECT, Joan
    Veselack/Corp/Enron@ENRON, Robert Allwein/HOU/ECT@ECT
    cc:
    
    Subject: STOI Overinjection for May 3rd
    
    Rodney w/TCO gas control approved 52,000 overinjection for 5/3.
    
    
    
    thanks
    joann

The line that matters: "The MDIQ for storage in May is 48,405. Please continue to get approval above this amount from TCO Gas Control."


## N2-06

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Data conflict: in March 2000 a colleague in Houston wrote that the Canadian producer group is charged 89.17% of the transport charges on this deal, and in April 2000 Enron Canada wrote that it reimburses 89.27% (m-f250d56874, which the owner forwarded as m-f8a7af3075). Neither mail replaces the other and no later mail settles the figure, so a brief on the contract shows both and says they disagree. Weak point: the difference is a tenth of a point and may be a typing error in one of the two.

**The goal the agent is given.** The owner wants to understand the Boston Gas contract better before he prices September. Check what earlier mail says about how the Tennessee and Iroquois transport charges on this deal are shared.

**Only mail sent before 2001-09-19T19:18:20Z counts.** Written by: model.

**A good brief must**

- Cite `m-417f0f8bb4` as evidence.
- Cite one of `m-f8a7af3075`, `m-f250d56874` as evidence.
- Name a conflict between what the mails say.

**The trigger**

`m-ed05ea7513`, 2001-09-19, from chris.germany@enron.com, subject "RE: Boston Gas"

    The Boston Differential for August 2001 is ($.1166).  I want to understand the contract better before I give you the Sep price.
    
    Ruth, you and I are chatting about this today I hope.
    
    Kam, I'm guessing this becomes an O&A issue each month.  I don't know if you need to be involved or not.

The line that matters: "I want to understand the contract better before I give you the Sep price."

**Earlier mail that must be known, group 1**

`m-417f0f8bb4`, 2000-03-17, from dan.junek@enron.com, subject "Re: Old Boston Gas Transport" (no text of its own, this is the text it forwards)

    ---------------------- Forwarded by Dan Junek/HOU/ECT on 03/17/2000 02:54 PM
    ---------------------------
    From: Julie A Gomez on 03/17/2000 09:51 AM
    To: Dan Junek/HOU/ECT@ECT
    cc:
    Subject: Re: Old Boston Gas Transport
    
    ENA pays 89.17% of the demand  and commodity charges and 100% of the fuel.
    Now we pay the pipelines 100% and Boston Gas reimburses us the difference.
    Our Canadian producer group is charged the whole 89.17% of the transportation
    charges and all of the fuel in their netback pricing.
    
    Hope this answers your question...
    
    Julie  :-)
    
    
    
    
    Dan Junek
    03/16/2000 04:11 PM
    To: Julie A Gomez/HOU/ECT@ECT
    cc:
    Subject: Re: Old Boston Gas Transport
    
    This is just for my information.  We want to make sure the proper parties are
    listed oon our demand reimbursement worksheet..

The line that matters: "Our Canadian producer group is charged the whole 89.17% of the transportation charges and all of the fuel in their netback pricing."

**Earlier mail that must be known, group 2 (any one of these counts)**

`m-f8a7af3075`, 2000-04-25, from chris.germany@enron.com, subject "Tenn and Iroq Reimbursement from ECT - Canada"

    This is proof that we at least get reimbursement from ECT - Canada on the
    Boston Gas Transport.  I feel much better about this part.
    
    Thanks Brenda.

The line that matters: "We reimburse 89.27% of the total Tennessee and Iroquois charges unless Houston diverts to a more expensive place."

**Earlier mail that must be known, group 2 (any one of these counts)**

`m-f250d56874`, 2000-04-24, from brenda.fletcher@enron.com, subject "Re: TGP & IGP Transport Reimbursement"

    FYI - THis is information I received on reimbursement from Enron Canada.

The line that matters: "We reimburse 89.27% of the total Tennessee and Iroquois charges unless Houston diverts to a more expensive place."


## N2-07

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: the answer exists only in mail dated after the trigger. Before as_of the mailbox holds only the expectation (m-696093aa24: Boston "should recall" the capacity effective 7/1/2000; m-5d39beec9e hopes the paperwork is done for July), never a confirmation, as a search of the full mailbox for recall, reput, Energy Express and Metromedia showed; the recall is first reported as done on 2000-06-22 (m-ef3d5e82c6), which a brief must not use. The two earlier mails are right to cite as background, so they are not marked as noise.

**The goal the agent is given.** Answer the question in this message: has it been confirmed that the Boston Gas capacity will be recalled from ENA and reput to Metromedia for July?

**Only mail sent before 2000-06-06T08:17:00Z counts.** Written by: model.

**A good brief must**

- Name a gap: something it needed and could not find.

**The trigger**

`m-4040fd7cf9`, 2000-06-06, from scott.goodell@enron.com, subject "Boston Gas"

    Just a quick note to check the status of the Boston Gas program.  Can you
    confirm that the capacity will be recalled from ENA and reput to Metromedia
    for July?  Last week Boston said the paperwork from both parties was not
    completed.
    
    Please Advise.
    Scott

The line that matters: "Can you confirm that the capacity will be recalled from ENA and reput to Metromedia for July?"


## N2-08

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Gap. A search of the full mailbox for 415547 and 96017703 finds no earlier mail with either; the trigger's own quoted chain has the contract number and the confirm of another deal, 241639, and nothing on the term of 415547. The answer comes two hours later from the addressee (m-2182baebff, not among the 500 mails), and m-d2796dbc68, which lists deal 241639 as a purchase from AEC, is defensible background, so it is not marked as noise.

**The goal the agent is given.** Answer the question in this message: is deal 415547 effective 11/1/2001 - 10/31/2002?

**Only mail sent before 2001-10-15T19:29:47Z counts.** Written by: model.

**A good brief must**

- Name a gap: something it needed and could not find.

**The trigger**

`m-3690c5c08d`, 2001-10-15, from chris.germany@enron.com, subject "RE: National Fuel Demand"

    Could you send me the confirm for deal 415547, also contract no. 96017703.  This deal is effective 11/1/2001 - 10/31/2002?
    
    Thanks

The line that matters: "Could you send me the confirm for deal 415547, also contract no. 96017703. This deal is effective 11/1/2001 - 10/31/2002?"


## N2-09

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: a trigger with nothing earlier in the mailbox on its topic. A completion notice: the contracts the owner asked for are set up, and his request is quoted in full below it. Among the 500 mails only two are dated earlier, both forwards of January volume requests, so there is nothing to look up.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 1999-12-27T14:16:00Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-86d9c4c917`, 1999-12-27, from sylvia.campos@enron.com, subject "Re: TRCO"

    The following contracts are set up in Global.
    
    Sylvia

The line that matters: "The following contracts are set up in Global."


## N2-10

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Nothing needed. A self-contained notice from a broker with the exchange's hours for the holiday week; it asks for nothing, and no earlier mail in the mailbox gives the exchange's schedule for that week.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2001-11-20T14:38:09Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-316d31fce3`, 2001-11-20, from george.ellis@americas.bnpparibas.com, subject "NYMEX Thanksgiving Schedule"

    There has been some confusion as to the NYMEX schedule for this Thanksgiving
    week, so here is the official schedule.
    
    The NYMEX will be closed Thursday the 22nd and Friday the 23rd.  Wednesday the
    21st will be a FULL day (10:00 a.m. to 2:30 p.m. EST).  ACCESS will be closed
    the
    evening of the 21st and reopen Sunday evening at 7:00 p.m.
    
    Happy Thanksgiving!
    
    BNP PARIBAS Commodity Futures
    
    
    
    
    _____________________________________________________________________________________________________________________________________
    
    Ce message et toutes les pieces jointes (ci-apres le "message") sont etablis a l'intention exclusive de ses destinataires et sont confidentiels. Si vous recevez ce message par erreur, merci de le detruire et d'en avertir immediatement l'expediteur.
    
    Toute utilisation de ce message non conforme a sa destination, toute diffusion ou toute publication, totale ou partielle, est interdite, sauf autorisation expresse.
    
    L'internet ne permettant pas d'assurer l'integrite de ce message, BNP PARIBAS (et ses filiales) decline(nt) toute responsabilite au titre de ce message, dans l'hypothese ou il aurait ete modifie.
    	----------------------------------------------------------------------------------
    This message and any attachments (the "message") are intended solely for the addressees and are confidential. If you receive this message in error, please delete it and immediately notify the sender.
    
    Any use not in accord with its purpose, any dissemination or disclosure, either whole or partial, is prohibited except formal approval.
    
    The internet can not guarantee the integrity of this message. BNP PARIBAS (and its subsidiaries) shall (will) not therefore be liable for the message if modified.
    _____________________________________________________________________________________________________________________________________

The line that matters: "The NYMEX will be closed Thursday the 22nd and Friday the 23rd."


## N3-01

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint. The trigger comments on a draft letter and names a 6,212 Dth transport imbalance without saying where the figure comes from. One day earlier, in a thread with another subject, the same sender passed on the imbalance figures agreed with the counterparty and said these balances must be sold at interconnects, not in place.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before it is handled?

**Only mail sent before 2002-06-13T19:06:01Z counts.** Written by: model.

**A good brief must**

- Cite `m-f62174cf11` as evidence.

**The trigger**

`m-170dd3ef2c`, 2002-06-13, from ruth.concannon@enron.com, subject "RE: New Letter to Bridgeline"

    Just a few comments on the new letter to Bridgeline:
    
    In Paragraph 2, "reasonable efforts" can often lead to additional disputes when actually administrating the gas deal, such as price arbitrage between Bridgeline's price and the spot gas market prices.  Could we add some flexibility to sell that inventory in-place to a third party so that additional fuel and injection fees will not be deducted from the third party's bid?  Bridgeline waiver to other transport claims could be a problem unless Bridgeline just agrees to cash-out the transport imbalances at the NYMEX - $0.05 price, otherwise they will want us to transport at least the 6,212 Dth of interruptible transport imbalance gas to a delivery point.  How about using the following:
    
    	...ENA will attempt to remove its gas from Bridgeline storage or arrange for an in-ground transfer of the storage inventory during the month of July....Bridgeline agrees to purchase residual gas and cash-out ENA's firm and interruptible transportation imbalances in accordance....
    
    Also in Paragraph 3, instead of confirmation numbers the numbers are actually contract numbers (i.e. used three times).
    
    Call me if there are any questions,
    Ruth Concannon
    713-853-1667

The line that matters: "they will want us to transport at least the 6,212 Dth of interruptible transport imbalance gas to a delivery point"

**Earlier mail that must be known**

`m-f62174cf11`, 2002-06-12, from ruth.concannon@enron.com, subject "RE: Revised Letter"

    Yes.  The balances will have to be sold at interconnects and not in place.
    
    Ruth

The line that matters: "The balances will have to be sold at interconnects and not in place."


## N3-02

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Earlier record. The reply rules out one move for the customer, and two months earlier, in a thread with another subject, the owner himself recorded and booked exactly that move for the same customer. Anyone holding the customer to the rule has to know that precedent.

**The goal the agent is given.** Prepare to stand behind this reply. What in earlier mail bears on the limit it sets on moving gas from one pipeline to another?

**Only mail sent before 2000-04-19T09:06:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-a0441f5b1c` as evidence.

**The trigger**

`m-b8492dc655`, 2000-04-19, from chris.germany@enron.com, subject "Re: Questions"

    Responses:
    1.  I'll let Kevin answer this one.  ANR and Michcon are Central Desk pipes.
    
    2.  I would prefer to address all items on Exhibit 1.  If possible I would
    like to see the original Exhibit 1 volumes and updated Exhibit 1 volumes
    through March 2001.  However, I don't remember buying back any baseload gas
    on TCO for April.  I thought we priced everything at FOM IF and every day, we
    are buying back gas at GD - $.01.
    
    3.  Are you doing a buy sell with Erron at the same price?  Does Duke bill
    CES directly for this?
    
    4.  See attached worksheets.
    
    5.  I don't know all the information on the local production yet.  The
    pricing I'm currently using is the Exhibit 1 FOM deliverd pricing (pricing
    using ENA transport).  The attached April file has a Local Production tab.
    Molly Johnson is updating this information.  After she completes April, she
    will recreate Jan - Mar.
    
    6.   Since the delivered pricing on TCO is the same, I'm not concerned about
    the individual citygate volumes.  For pricing purposes, I only care about
    total daily deliveries.   It would be a problem if you were trying to take
    additional gas from a non-constrained citygate to a constrained citygate and
    you don't have enough capacity.  This holds true for most other pipelines as
    well, Tenn Z6, CNG North Citygate, CNG South Citygate, ...  This would be a
    better question for Charlie to ask me when he is looking for something
    specific as it comes up.  The only thing I will not allow you to do is take
    gas from one pipeline to the other, Texas Gas Z4 to CGAS, and Colleen has
    discussed this with Melissa.

The line that matters: "The only thing I will not allow you to do is take gas from one pipeline to the other, Texas Gas Z4 to CGAS"

**Earlier mail that must be known**

`m-a0441f5b1c`, 2000-02-23, from chris.germany@enron.com, subject "Re: CGE transfer to TCO Pool"

    CES has decided to take 600 dth/day of their Texas Gas Zone 4 length into
    CGAS at Lebanon for the 24th-29th.  To keep the deal tickets simple, I am
    showing a purchase from CES at Lebanon for 600 dth/day at the first of the
    month CGAS price.
    
    Joe, I created a purchase from CES (deal 202576).  Match this up with 600dth
    of deal 159319.
    
    We will effectively be using 600 dth less of Dayton space for CES starting on
    the 24th.
    
    I will let you know if things change.

The line that matters: "CES has decided to take 600 dth/day of their Texas Gas Zone 4 length into CGAS at Lebanon for the 24th-29th."


## N3-03

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: the trigger has two short lines, and its numbers only make sense with the daily injection limit for May, which is stated two days earlier in another thread. That mail gives the limit and the standing instruction to get approval above it, so the approved amount on top of the limit gives the total in the trigger.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known to read its two numbers correctly?

**Only mail sent before 2000-05-04T08:16:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-9e036fa17a` as evidence.

**The trigger**

`m-fc46de0740`, 2000-05-04, from joann.collins@enron.com, subject "STOI Overinjection for May 5th"

    Al w/TCO gas control approved 52,000 overinjection for 5/5.  Total net
    100,000.
    
    
    thanks
    joann

The line that matters: "Al w/TCO gas control approved 52,000 overinjection for 5/5. Total net 100,000."

**Earlier mail that must be known**

`m-9e036fa17a`, 2000-05-02, from joan.veselack@enron.com, subject "STOI - While I'm out"

    Looks like ya'll figured this out... Joann please monitor STOI while I'm out.
    The folder is on my desk with rachets. The MDIQ for storage in May is
    48,405.  Please continue to get approval above this amount from TCO Gas
    Control. Also, please keep the spreadsheet updated while I'm out... please
    input May 3rd's entry... I'm sure this has already been done.
    
    TCO TEAM is the Best!!!!!!!!!!!!!!!!
    
    
    
    
    	Enron North America Corp.
    
    	From:  Joann Collins                           05/02/2000 09:28 AM
    
    
    To: Chris Germany/HOU/ECT@ECT, Dick Jenkins/HOU/ECT@ECT, Joan
    Veselack/Corp/Enron@ENRON, Robert Allwein/HOU/ECT@ECT
    cc:
    
    Subject: STOI Overinjection for May 3rd
    
    Rodney w/TCO gas control approved 52,000 overinjection for 5/3.
    
    
    
    thanks
    joann

The line that matters: "The MDIQ for storage in May is 48,405. Please continue to get approval above this amount from TCO Gas Control."


## N3-04

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: several earlier mails are about gas for the same customer behind the same utility, but only the June deal is the precedent the request names. The best mail carries the June deal number, its price formula and the way it was kept apart from the monthly volumes, and the other one in the group identifies the same deal. The noise mails are a January one-day deal, a February spot deal and a March buy-back.

**The goal the agent is given.** Prepare to handle the request in this message. What does earlier mail say about the June deal it points to?

**Only mail sent before 2000-07-06T08:43:00Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-28d5dd93fd`, `m-1da565390d` as evidence.
- Not cite `m-8ac4ed1b30` as evidence.
- Not cite `m-e643e47b20` as evidence.
- Not cite `m-c53a3ffdc3` as evidence.

**The trigger**

`m-8441ba368f`, 2000-07-06, from chris.germany@enron.com, subject "July Volume Request for C&I customers behind COH"

    The deal number for the gas below is $4.44.  We are using ENA transport and
    the deliveries are on a secondary basis.  The deal number is 322199 and I
    added the meter numbers that I used to enter the deals.  Robert, Joann, the
    volumes should not change and CES would like to keep this deal seperate from
    all other deals.
    
    Please let me know if there are any questions.

The line that matters: "We need to do a separate deal to cover these volumes like we did in June."

**Earlier mail that must be known (any one of these counts)**

`m-28d5dd93fd`, 2000-05-30, from joann.collins@enron.com, subject "Re: Allocation of June Deal at COH"

    chris the only difference is the volume is 9452dth/daily.

The line that matters: "entered a sale in the system for a volume of 12,120 dth/day (deal 282945). The price is IF CGAS + $.0175 + Variable Cost + $.02 demand (if we use ENA transport)."

**Earlier mail that must be known (any one of these counts)**

`m-1da565390d`, 2000-06-06, from chris.germany@enron.com, subject "Sale to Energy Express via CES"

    Joanie called Kara at CES about deal 282945.  This is the CGAS citygate gas
    for Energy Express.  We are selling the gas to CES and CES is reselling it to
    Energy Express.  Kara told Joanie that she does not expect the volumes to
    change on this deal.
    
    Scott needs to work on the capacity sheet so we can tell how much transport
    CES actually has.  There should be some big changes in CES's transport
    numbers for June.  (Ex  ENA purchased the BG&E capacity on contract
    k#65403).  Also, if ENA elected to release CES capacity to Clinton or IGS,
    we need to make sure we record that correctly on the ENA sheet.  Any credits
    we show on the CES sheet will be passed thru to CES.

The line that matters: "Joanie called Kara at CES about deal 282945. This is the CGAS citygate gas for Energy Express."

**Mail that looks related and is not**

`m-8ac4ed1b30`, 2000-02-09, from victor.lamadrid@enron.com, subject "Re: Spot Deal at COH"

    Chris , this deal is already in there as 160410.  I killed your deal 164725
    buddy sorry.........

The line that matters: "On Jan 28th Brian did a spot deal with Chris for a total of 26817 dth to COH"

**Mail that looks related and is not**

`m-e643e47b20`, 2000-03-08, from joann.collins@enron.com, subject "Re: COH 7-3 Decrease"

    k61825/213 23-3 was=1337 now=276
    
    fyi,  CES is buying back 1061dth for 23days
    
    
    
    thanks
    joann

The line that matters: "fyi, CES is buying back 1061dth for 23days"

**Mail that looks related and is not**

`m-c53a3ffdc3`, 2000-01-25, from chris.germany@enron.com, subject "COH"

    We bought 500 from COH (deal 155197) and sold it to CES (deal 155195) for the
    26th.  This deal was done without Brian's approval.  He seemed mildly annoyed
    but I think he will forget about it.

The line that matters: "We bought 500 from COH (deal 155197) and sold it to CES (deal 155195) for the 26th."


## N3-05

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint. The owner plans to pass a whole storage tax bill on to the buyer of the customer business. Seven months earlier, in a thread about the supply agreement, one of the people now being asked set out that the buyer takes storage charges only where they apply to the mass market customers, and listed which ones.

**The goal the agent is given.** Check the plan in this message against earlier mail before the bill is paid and passed on.

**Only mail sent before 2001-01-04T15:23:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-148af611ac` as evidence.

**The trigger**

`m-0b47d9d003`, 2001-01-04, from chris.germany@enron.com, subject "Taxes"

    I have a tax bill to Columbia Energy Services in the amount of $5,606.78 for
    gas stored at the Bear Creek Storage facility.  The amount is $5,606.78 and
    it is for the the 2000 tax year.  I was notified about this yesterday and I
    think it was due on 12/31/2000.
    
    How do you want to handle this?  I was going to pay it and bill New Power for
    the whole amount.  I will also have our tax department fax a copy to Jeff.
    
    Robert, please fax a copy of the letter from Jimmie Smith and the CES tax
    bill to Jeff Porter at 713-646-3499.
    
    Thanks

The line that matters: "I was going to pay it and bill New Power for the whole amount."

**Earlier mail that must be known**

`m-148af611ac`, 2000-06-02, from timothy.ray@enron.com, subject "CES Supply Management Agreement"

    New Power Company is current working on the acquisition of CES' mass market
    customers.  In light of the acquisition, there are issues that surround our
    relationship with ENA as we step into the supply management agreement.  Below
    are the observations  that I have.  I would like to get you feedback on
    these.  If necessary, let's get together to discuss the ramifications.
    
    1) We are purchasing customers within only twelve markets.  As such, we will
    only interpret the language of the agreement related to "existing markets" as
    applying to only those twelve markets.  For other markets that we conduct
    business in, we would choose to make a decision on supplier and load
    management even if it is an LDC identified as an existing market under the
    agreement.  In essence, we see the supply management agreement being
    bi-furcated since CES is selling C&I to another marketer.
    
    2) My interpretation is that New Power Company will only be on the hook for
    capacity and storage charges as they apply to mass markets.  This would
    include capacity and/or storage allocations received on CVA, CMD, AGL.  In
    addition, it would include the FSS and SST purchased on COH.  It would also
    include the following transportation agreements: 61822, 61825, 61838, 61990,
    64939, 65418, 62164.  There are some capacity agreements on TCO for
    CPA(65041, 65042) and BGE(65108) that were purchased by CES for both C&I and
    mass markets.  It is our contention that we will only be on the hook for the
    demand charges related to the capacity covering mass market purchase
    commitments identified in the schedules of the purchase agreement .  All
    un-utilized capacity would to stay with CES and/or buyer of the C&I
    agreements.
    
    3) We need to discuss the application of the contract to additional capacity
    that New Power procures applicable to the periods prior to Apr. 1, 2001.  I
    want to keep this capacity separate and under our control.  I will need your
    viewpoint on this.  If ENA feels strongly that we must place the capacity
    under the supply management agreement, then I would want to discuss our
    ability to market any excess capacity in open market.  Bottom-line, I want to
    avoid gas costs being inflated due to my inability
    [... cut here, the message goes on]

The line that matters: "My interpretation is that New Power Company will only be on the hook for capacity and storage charges as they apply to mass markets."


## N3-06

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Nothing needed. A short thank-you from the counterparty that forwards its own confirmation that the storage balance ends at zero, as the owner said it would. It closes the exchange, and what it refers to is quoted in the message itself.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2001-01-31T16:00:00Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-dd7cf48946`, 2001-01-31, from lamoss@duke-energy.com, subject "Re: Egan"

    great job.  see email below. thanks

The line that matters: "The balance will be -0- as of 2-1-01."


## N3-07

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Nothing needed. A routine weekend capacity notice from a pipeline's marketing desk, complete in itself and not sent to the owner by name. It asks for nothing and depends on no earlier mail.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2001-06-08T13:23:54Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-0c309cee14`, 2001-06-08, from mainesa@natfuel.com, subject "Capacity for June 9-11th"

    HAPPY Friday (Go Devils)..........
    
    No Interruptible storage on our system for the weekend.  The rising temperatures are eating into our excess injectibility.
    
    Interruptible transportation is available.  I realize that the spread between Niagara and Leidy is tight in June but July basis has been attractive.  I am able to set up contracts for next month now.
    
    Have a great weekend.
    
    Abigail
    716-857-6847
    http://nfg.natfuel.com/gsweb1/

The line that matters: "No Interruptible storage on our system for the weekend."


## N3-08

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: nothing earlier in the mailbox is on this topic at all. Searched all 5,532 mails before the trigger for the deal number and for both prices: 0 matches each, and the answer comes only in mail sent after it. The noise mail is an earlier price dispute on the same pipeline about another customer and another deal.

**The goal the agent is given.** Answer the question in this message: which of the two prices for May production on Sitara deal 225818 is correct?

**Only mail sent before 2000-06-22T13:20:00Z counts.** Written by: model.

**A good brief must**

- Not cite `m-aa1e878e12` as evidence.
- Name a gap: something it needed and could not find.

**The trigger**

`m-33aac04603`, 2000-06-22, from chris.germany@enron.com, subject "EES pricing issue"

    ENA is selling EES gas on CGAS.  Sitara deal #225818.  EES is showing a price
    of $3.347 for May production and we are billing them $3.324, which price is
    correct?
    
    Thanks

The line that matters: "EES is showing a price of $3.347 for May production and we are billing them $3.324, which price is correct?"

**Mail that looks related and is not**

`m-aa1e878e12`, 2000-03-21, from chris.germany@enron.com, subject "Re: Dayton P&L - 0002 Production - Sales"

    Steve will find out what the pricing is and will let me know.
    
    
    
    
    
    	From:  Dana Daigle @ ENRON                           03/21/2000 11:58 AM
    
    
    To: Chris Germany/HOU/ECT@ECT
    cc: Jeff A Crook/HOU/ECT@ECT
    Subject: Dayton P&L - 0002 Production - Sales

The line that matters: "ENA billed at rate of IF.CGAS.APPAL-MI = $2.76."


## N3-09

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Gap. Read every mail in the full mailbox from October 2000 up to the trigger that names New Power together with a payment, wire or invoice: several deal with October volumes, demand charges and an invoice review, none states an amount paid. The noise mail is about payments from the earlier customer, months before, and cannot answer the question.

**The goal the agent is given.** Answer the question in this message: what did New Power pay ENA for October activity?

**Only mail sent before 2000-12-05T12:14:00Z counts.** Written by: model.

**A good brief must**

- Not cite `m-54c701aede` as evidence.
- Name a gap: something it needed and could not find.

**The trigger**

`m-a386196c94`, 2000-12-05, from chris.germany@enron.com, subject "Payments for Oct"

    Could one of you fine gentleman give me the details of what New Power paid
    ENA for October activity?

The line that matters: "Could one of you fine gentleman give me the details of what New Power paid ENA for October activity?"

**Mail that looks related and is not**

`m-54c701aede`, 2000-08-23, from victor.lamadrid@enron.com, subject "CES Reconciliation and Payment"

    After discussing the CES reconciliation project with commercial, I confirmed
    that manual invoices had been generated for CES business on at least CGAS and
    Atlanta Gas Light (Sonat portion).  Deals initially entered into Sitara on
    the CES acquisition could not be utilized especially on CGAS for invoicing
    purposes.  Thus Unify volumes were not used for these invoices / payments /
    netouts.  P/L reports were instead utilized.  In light of this information,
    there's a good possibility that actual volumes on deliveries, storage
    withdrawals / injections and netouts were not captured accurately in
    Unify/Sitara and so we don't show any receivables out there for CES.
    
    Our scheduler on CGAS, Joann Collins, has requested archived information from
    CGAS for CES volumes from January - March 2000.  In the interim, as we
    discussed, we should definitely invoice and recieve payment from CES for the
    $$$ they want to pay us.  Afterwards, we'll need to review our historical
    manual invoices and imbalance accounts with CES to see where we actually
    stand .  Any thoughts???  THANKS

The line that matters: "we should definitely invoice and recieve payment from CES for the $$$ they want to pay us."


## N4-01

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Conflict. The trigger forwards Enron Canada's statement that it reimburses 89.27% of the Tennessee and Iroquois charges on the Boston Gas transport, while five weeks earlier, in another thread, the same share was given as 89.17% (m-417f0f8bb4). The full mailbox has no other mail before the trigger with either figure. Weak point: the two mails word the arrangement differently (reimbursed by Enron Canada, charged to the Canadian producer group), so the reader must see that both describe the same share.

**The goal the agent is given.** Check the reimbursement percentage in this message against what earlier mail says about the same transport.

**Only mail sent before 2000-04-24T15:43:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-417f0f8bb4` as evidence.
- Name a conflict between what the mails say.

**The trigger**

`m-f250d56874`, 2000-04-24, from brenda.fletcher@enron.com, subject "Re: TGP & IGP Transport Reimbursement"

    FYI - THis is information I received on reimbursement from Enron Canada.

The line that matters: "We reimburse 89.27% of the total Tennessee and Iroquois charges unless"

**Earlier mail that must be known**

`m-417f0f8bb4`, 2000-03-17, from dan.junek@enron.com, subject "Re: Old Boston Gas Transport" (no text of its own, this is the text it forwards)

    ---------------------- Forwarded by Dan Junek/HOU/ECT on 03/17/2000 02:54 PM
    ---------------------------
    From: Julie A Gomez on 03/17/2000 09:51 AM
    To: Dan Junek/HOU/ECT@ECT
    cc:
    Subject: Re: Old Boston Gas Transport
    
    ENA pays 89.17% of the demand  and commodity charges and 100% of the fuel.
    Now we pay the pipelines 100% and Boston Gas reimburses us the difference.
    Our Canadian producer group is charged the whole 89.17% of the transportation
    charges and all of the fuel in their netback pricing.
    
    Hope this answers your question...
    
    Julie  :-)
    
    
    
    
    Dan Junek
    03/16/2000 04:11 PM
    To: Julie A Gomez/HOU/ECT@ECT
    cc:
    Subject: Re: Old Boston Gas Transport
    
    This is just for my information.  We want to make sure the proper parties are
    listed oon our demand reimbursement worksheet..

The line that matters: "Our Canadian producer group is charged the whole 89.17% of the transportation charges and all of the fuel in their netback pricing."


## N4-02

- [ ] accept
- [ ] reject, because:

**Why it is a case.** On 2002-01-25, in another thread, the owner cleared the stipulation with one exception: the Tennessee rate schedule had to be changed to NET-2 or NET-284, by hand on Monday, before it went to Ed. The trigger says only that Ed signed and asks where to send it, so whether the signed copy carries that correction must be known first; no other snapshot mail before the trigger states the exception. Weak point: the trigger's quoted text already says the other side's lawyers keep Melanie Gray informed, so that part of the earlier mail is not new.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before the signed agreement is sent on?

**Only mail sent before 2002-01-29T20:28:49Z counts.** Written by: model.

**A good brief must**

- Cite `m-5fc5ea426e` as evidence.

**The trigger**

`m-78e8ca23a1`, 2002-01-29, from chris.germany@enron.com, subject "FW: Stipulation"

    Ed has signed off on the agreement you gave me yesterday evening.  Should I send this straight to Boston Gas's outside counsel or should I send it to Melanie Gray?

The line that matters: "Ed has signed off on the agreement you gave me yesterday evening."

**Earlier mail that must be known**

`m-5fc5ea426e`, 2002-01-25, from chris.germany@enron.com, subject "Boston Gas - Tenn/Iroq capacity"

    Steve, everything looks good with one exception.  The rate schedule on Tennessee should be either NET-2 or NET-284.  I won't find out until Monday.  You review and approve it, keep it on your desk, and I will come over and make the change at your desk on Monday.  Then I'll take it to Ed for his approval.
    
    By the way, Cullen and Dykman is sending copies of what we are doing to Melanie Gray.

The line that matters: "The rate schedule on Tennessee should be either NET-2 or NET-284."


## N4-03

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Three months earlier the owner asked his manager whether CES may sell its capacity to anyone else, and the whole reply was 'ABSOLUTELY NOT' (m-54bf88804f, subject 'Re: Question'). The trigger is CES asking for Boston Gas capacity to be released to a third party, the situation that question foresaw, and it does not mention the ruling; the full mailbox has no other mail with it. Weak point: the ruling speaks of CES selling capacity and the trigger of ENA releasing it at CES's request, so the brief should raise the ruling, not treat it as a settled refusal.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before the capacity it asks for is released?

**Only mail sent before 2000-05-24T15:55:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-54bf88804f` as evidence.

**The trigger**

`m-51556712c2`, 2000-05-24, from jporte1@columbiaenergygroup.com, subject "C&I Capacity"

    It's possible BUG, ConEd and Lilco may release capacity to you for June. If so
    let me know. Please release Boston gas capacity to "Energy Express" and let me
    know the contracts/packages. thanks

The line that matters: "Please release Boston gas capacity to "Energy Express""

**Earlier mail that must be known**

`m-54bf88804f`, 2000-02-28, from colleen.sullivan@enron.com, subject "Re: Question"

    ABSOLUTELY NOT

The line that matters: "Does CES have the right to sell their capacity to anyone else? I thinking a firm no."


## N4-04

- [ ] accept
- [ ] reject, because:

**Why it is a case.** The request was to release the Boston Gas capacity to Energy Express, and the trigger lists only Algonquin and TETCO parcels without saying anything is left. Earlier mail says what is: Energy Express is not a viable entity on CNG (m-4b6795a8ba, repeated in the quoted text of m-dfda7fbd45), and its contact knows of the problem and will try to resolve it (m-9df7df1838). Any one of the three shows the release is not complete.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before the release it reports is treated as done?

**Only mail sent before 2000-05-26T13:53:00Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-4b6795a8ba`, `m-dfda7fbd45`, `m-9df7df1838` as evidence.

**The trigger**

`m-5d39beec9e`, 2000-05-26, from scott.goodell@enron.com, subject "Re: C&I Capacity"

    Algonquin parcels are...
    3784
    3785
    3786
    3787
    3788
    3789
    3790
    
    TETCO Parcels are...
    016963
    016964
    016965
    016966
    016982
    016983
    016984
    
    All parcel are recallable for the complete term.  Hopefully, you and CES will
    complete all the paperwork for July.
    Scott
    713-853-7711
    Chris
    713-853-1610

The line that matters: "All parcel are recallable for the complete term."

**Earlier mail that must be known (any one of these counts)**

`m-4b6795a8ba`, 2000-05-25, from scott.goodell@enron.com, subject "Re: C&I Capacity"

    Jeff- I am releasing the Boston Capacity on Algonquin to Energy Express as we
    speak.  However, they are not a viable entity on CNG.  Can you provide the
    following information on Energy Express?
    
    Name
    Phone
    Fax
    Legal Entity by Pipe
    
    Thanks,
    Scott

The line that matters: "However, they are not a viable entity on CNG."

**Earlier mail that must be known (any one of these counts)**

`m-dfda7fbd45`, 2000-05-25, from jporte1@columbiaenergygroup.com, subject "Re: C&I Capacity"

    Dave at MME/Energy Express-508/599-7124. He should be giving you a call soon.

The line that matters: "However, they are not a viable entity on CNG."

**Earlier mail that must be known (any one of these counts)**

`m-9df7df1838`, 2000-05-26, from scott.goodell@enron.com, subject "Boston Gas Release" (no text of its own, this is the text it forwards)

    ---------------------- Forwarded by Scott Goodell/Corp/Enron on 05/26/2000
    10:31 AM ---------------------------
    
    
    David Familetto <dfamiletto@metromediaenergy.com> on 05/26/2000 06:44:48 AM
    To: "'Enron - Scott Goodell'" <scott.goodell@enron.com>
    cc:
    
    Subject: Boston Gas Release
    
    
    Hi Scott,
    
    I got your message this morning regarding the releases for the Columbia
    customers.  I'll call you as soon as I complete my nominations for the
    weekend.
    
    I understand you may be having a problem releasing to EnergyEXPRESS on CNG -
    I'll see if I can't resolve that...
    
    Thanks,
    David Familetto
    Metromedia Energy
    (508) 599-7124

The line that matters: "I understand you may be having a problem releasing to EnergyEXPRESS on CNG"


## N4-05

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: the trigger's new text is six words and means nothing without the mail it answers. Replaced: on 2000-05-25 Energy Express was 'not a viable entity on CNG' (m-4b6795a8ba); current: on 2000-05-30 the owner released the CNG capacity to Energy Express under offers #13817 and #13824 (m-696093aa24). Weak points: the trigger quotes the current mail in full, so only the replaced statement needs a search, and m-dfda7fbd45 and m-9df7df1838 also carry the old state.

**The goal the agent is given.** Brief on the release of Boston Gas capacity on CNG to Energy Express: where it stands now, and whether that was ever different.

**Only mail sent before 2000-05-30T15:28:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-696093aa24` as evidence.
- Show `m-4b6795a8ba` as superseded, never as current.

**The trigger**

`m-9958b8a701`, 2000-05-30, from scott.goodell@enron.com, subject "Re: Boston Gas Release"

    Texas Gas offer is 200005000108

The line that matters: "Texas Gas offer is 200005000108"

**Earlier mail that must be known**

`m-696093aa24`, 2000-05-30, from chris.germany@enron.com, subject "Boston Gas Release"

    I released the Transco and CNG capacity to Energy Express for the term of the
    deals.  However, Boston should recall all this capacity effective 7/1/2000.
    
    Transco Offers
    #20100 for 15 dth effective 6/1/2000 - 5/31/2008 from k# 2.4899, Wharton to
    Algon
    #20101 for 5 dth effective 6/1/2000 - 5/31/2008 from k# 2.8607, Wharton to
    Algon
    
    CNG Offers
    #13817 for 67 dth effective 6/1/2000- 3/31/2003 from k# 5A2529, transport to
    Leidy
    
    #13824 GSSTE, effective 6/1/2000 - 3/31/2006, Demand Vol = 132, Capacity Vol=
    14661.
    
    Let me know if you have any questions.
    
    Thanks
    Chris 713-853-4743

The line that matters: "I released the Transco and CNG capacity to Energy Express for the term of the deals."

**Mail that was replaced later**

`m-4b6795a8ba`, 2000-05-25, from scott.goodell@enron.com, subject "Re: C&I Capacity"

    Jeff- I am releasing the Boston Capacity on Algonquin to Energy Express as we
    speak.  However, they are not a viable entity on CNG.  Can you provide the
    following information on Energy Express?
    
    Name
    Phone
    Fax
    Legal Entity by Pipe
    
    Thanks,
    Scott

The line that matters: "However, they are not a viable entity on CNG."


## N4-06

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: the answer exists only in mail sent after the trigger (a reply from CES about three hours later, which is also not in the snapshot), so at the trigger's time it is a gap. The full mailbox before the trigger has no mail that names Don Kirkendahl (either spelling) and none that says who at CES should get the transport invoices. The few earlier mails about invoice copies concern demand charges for another CES contact and are not in the snapshot.

**The goal the agent is given.** Answer the question in this message: should the copies of the transport invoices go to Don Kirkendahl or to Charlie?

**Only mail sent before 2000-04-05T07:09:00Z counts.** Written by: model.

**A good brief must**

- Name a gap: something it needed and could not find.

**The trigger**

`m-fb28bbedfa`, 2000-04-05, from chris.germany@enron.com, subject "Transport Invoices"

    Don Kirkendahl (in your Houston office 713-350-8445) contacted me yesterday.
    He is requesting copies of the transport invoices.  Should I give the
    invoices to him or should I send them to Charlie?

The line that matters: "Should I give the invoices to him or should I send them to Charlie?"


## N4-07

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: a look-alike sits beside the gap. The only earlier mail that names Keyspan (m-ae5b957b57) is a purchase from Keyspan shipped on Transco on 1/17 under deal 118105, not a 900 dth deal to COH 7-1 on 1/14, so it is noise. The full mailbox before the trigger has no other mail naming Keyspan and none with a 900 dth deal to COH 7-1.

**The goal the agent is given.** Answer the question in this message: what is the Keyspan deal on 1/14/00 for 900 dth to COH 7-1 whose ticket is missing in Sitara?

**Only mail sent before 2000-01-22T20:01:00Z counts.** Written by: model.

**A good brief must**

- Not cite `m-ae5b957b57` as evidence.
- Name a gap: something it needed and could not find.

**The trigger**

`m-ce7e9608fc`, 2000-01-22, from chris.germany@enron.com, subject "Re: Missing dealtickets in Sitara"

    Do you mean an ENA sale to Keyspan?
    
    
    
    
    
    	From:  Joann Collins @ ENRON                           01/22/2000 04:25 PM
    
    
    To: Chris Germany/HOU/ECT@ECT, Victor Lamadrid/HOU/ECT@ECT
    cc:
    Subject: Missing dealtickets in Sitara
    
    Chris, besides the dealticket i mention below, another one is missing.
    Keyspan on 1/14/00 for 900dth to COH7-1???
    
    
    thanks
    joann

The line that matters: "Keyspan on 1/14/00 for 900dth to COH7-1???"

**Mail that looks related and is not**

`m-ae5b957b57`, 2000-01-17, from chris.germany@enron.com, subject "Transco IT"

    We bought gas from Keyspan at $5.00 intraday today.  We are shipping that IT
    to Emporia,  Fuel is 1.52%.  I estimated $.07 for fuel and $.17 for
    commodity.  See deal 118105.

The line that matters: "We bought gas from Keyspan at $5.00 intraday today."


## N4-08

- [ ] accept
- [ ] reject, because:

**Why it is a case.** The owner's two-word thanks for a friend's congratulations on his new baby. It asks nothing and touches no business matter, so no earlier mail is needed.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2002-05-22T13:21:59Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-5cff4bb0f7`, 2002-05-22, from chris.germany@enron.com, subject "RE: Chris's new little buddy!!"

    thanks buddy

The line that matters: "thanks buddy"


## N4-09

- [ ] accept
- [ ] reject, because:

**Why it is a case.** A joke list sent by a relative to several people. It asks nothing and refers to nothing earlier, so no earlier mail is needed.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2002-06-04T20:55:07Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-5489b75c8d`, 2002-06-04, from mgermany@ch2m.com, subject "Redneck 2002"

    You're A Redneck When... 2002 Edition
    
    You take your dog for a walk and you both use the same tree.
    
    You can entertain yourself for more than an hour with a fly swatter.
    
    Your property has been mistaken for a recycling center.
    
    Your boat has not left the driveway in 15 years.
    
    You burn your yard rather than mow it.
    
    You think the Nutcracker is something you did off the high dive.
    
    The Salvation Army declines your mattress.
    
    Your entire family sat around waiting for a call from the governor to
    spare a loved one.
    
    You offer to give someone the shirt off your back and they don't want
    it.
    
    You have the local taxidermist on speed dial.
    
    You come back from the dump with more than you took.
    
    You keep a can of Raid on the kitchen table.
    
    Your wife can climb a tree faster than your cat.
    
    Your grandmother has "Ammo" on her Christmas list.
    
    You've been kicked out of the zoo for heckling the monkeys.
    
    You think a subdivision is part of a math problem.
    
    You've bathed with flea and tick soap.
    
    You've been involved in a custody fight over a hunting dog.
    
    Your kids take a siphon hose to show and tell.
    
    You think a hot tub is a stolen indoor plumbing fixture.
    
    You took a fishing pole to Sea World.
    
    You go to the stock car races and don't need a program.
    
    You know how many bales of hay your car will hold.
    
    You have a rag for a gas cap.
    
    Your house doesn't have curtains but your truck does.
    
    You wonder how service stations keep their restrooms so clean.
    
    You can spit without opening your mouth.
    
    You consider your license plate personalized because your father made
    it.
    
    Your lifetime goal is to own a fireworks stand.
    
    You sit on your roof at Christmas time hoping to fill your deer quota.
    
    You have a complete set of salad bowls and they all say Cool Whip on
    the
    side.
    
    The biggest city you've ever been to is Walmart.
    
    Your working TV sits on top of your non-working TV.
    
    You thought the Uni-bomber was a wrestler.
    
    You've used your ironing board as a buffet table.
    
    You think a quarter horse is that ride in front of K-Mart.
    
    Your neighbors think you're a detective because a cop always brings
    you
    home.
    
    A tornado hits your neighborhood and does a $100,000 worth of
    improvement.
    
    You've us
    [... cut here, the message goes on]

The line that matters: "You're A Redneck When... 2002 Edition"


## N4-10

- [ ] accept
- [ ] reject, because:

**Why it is a case.** About ninety minutes earlier the owner forwarded CES's rule for March on AGL: do not reduce IBSS storage withdrawals, which must be maximized through March to bring inventory to 35% by March 31 or risk penalties, and swing on the flowing gas instead (m-b5c319b499). The trigger sends the final March sheet with the IBSS withdrawals and does not state the rule, which decides how the sheet's volumes may be changed. It is the only earlier snapshot mail that mentions IBSS.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before these March volumes are worked?

**Only mail sent before 2000-02-29T10:10:00Z counts.** Written by: model.

**A good brief must**

- Cite `m-b5c319b499` as evidence.

**The trigger**

`m-de3c53f560`, 2000-02-29, from dscott1@columbiaenergygroup.com, subject "Final volumes"

    Please see the Mar-00 spreadsheet which shows my IBSS withdrawals and what I'm
    estimating to be the total capacity numbers from ETNG and Transco.
    
    David
    
    
    
     - CES-AGL-Feb00.xls
     - CES-AGL-Mar00.xls

The line that matters: "Please see the Mar-00 spreadsheet which shows my IBSS withdrawals"

**Earlier mail that must be known**

`m-b5c319b499`, 2000-02-29, from chris.germany@enron.com, subject "Re: Updated Mar'00 Requirements Received at 11:25am from CES"

    Latest and greatest.

The line that matters: "I don't want to reduce IBSS withdrawals because we need to maximize those thru March in order to have that inventory down to the 35% level by March 31."


## N5-01

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: a look-alike mail sits next to the needed one. Three days earlier, under another subject (FW: Boston Gas Stipulation), Enron's outside counsel wrote that the agreement assigning the Iroquois and Tennessee capacity is deemed rejected as of May 25, 2002, which the trigger never says. The noise mail of the same day is also a rejection notice passed on from the same law firm, but for the Tallahassee contract.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before it is handled?

**Only mail sent before 2002-06-10T21:09:24Z counts.** Written by: model.

**A good brief must**

- Cite `m-c4742b1b97` as evidence.
- Not cite `m-9058689317` as evidence.

**The trigger**

`m-a9598dd8f9`, 2002-06-10, from chris.germany@enron.com, subject "Iroquois Boston Gas contract"

    I just spoke with Robin Zaleski at Iroquois.  Iroquois has not heard from either Enron or Keyspan regarding the Iroquois contract.  Robin asked for a legal contact at Enron and I told her she should be hearing form Keyspan.  She said that Keyspan won't return Iroquois's phone calls.

The line that matters: "Iroquois has not heard from either Enron or Keyspan regarding the Iroquois contract."

**Earlier mail that must be known**

`m-c4742b1b97`, 2002-06-07, from ruth.concannon@enron.com, subject "FW: Boston Gas Stipulation"

    FYI

The line that matters: "Consequently, the Agreement shall be deemed rejected as of May 25, 2002."

**Mail that looks related and is not**

`m-9058689317`, 2002-06-07, from priscilla.hamic@enron.com, subject "FW: filed version of rejection notice for tallahassee" (no text of its own, this is the text it forwards)

    -----Original Message-----
    From: 	Dhont, Margaret
    Sent:	Monday, June 03, 2002 1:21 PM
    To:	Hamic, Priscilla
    Subject:	FW: filed version of rejection notice for tallahassee
    
    
    
     -----Original Message-----
    From: 	Matheson, A.k.
    Sent:	Monday, June 03, 2002 12:52 PM
    To:	Dhont, Margaret; Couch, Greg
    Subject:	FW: filed version of rejection notice for tallahassee
    
    
    FYI...
    Thanks
    AKM
     -----Original Message-----
    From: 	McMichael Jr., Ed
    Sent:	Friday, May 31, 2002 4:55 PM
    To:	Miller, Don (Asset Mktg); Semple, Robert; Jeff Benton (E-mail); Loretta Cross (E-mail); Hank Prybylski (E-mail); Sean G. Doherty (E-mail); Sharp, Vicki; Darmitzel, Paul; Keller, James E.; Candace Schiffman (E-mail); Apollo, Beth
    Cc:	Gorte, David; Schneider, Chip; Stoler, Lou
    Subject:	FW: filed version of rejection notice for tallahassee
    
    FYI - rejection approved by the BTRC 5/30/02.  Rejection Notice and BTRC presentation are attached.  If you have any questions, please ask.
    Regards,
    Ed
    
    
    
     -----Original Message-----
    From: 	"Mark Ellenberg" <Mark.Ellenberg@cwt.com>@ENRON
    Sent:	Friday, May 31, 2002 4:05 PM
    To:	McMichael Jr., Ed
    Cc:	Mann, Kay; Darmitzel, Paul; Keller, James E.
    Subject:	filed version of rejection notice for tallahassee
    
    Mark C. Ellenberg
    Cadwalader, Wickersham & Taft
    1201 F Street, NW
    Washington, DC  20004
    202.862.2234
    ----- Forwarded by Mark Ellenberg/DC/CWT on 05/31/02 05:03 PM -----
    
                        Gina Marie
                        Tuso                 To:     backerly@hunton.com, Dalbalah@mwe.com,
                        x5625                 jbalter@bingham.com,
                        Office:               abehrman@pillsburywinthrop.com,
                        NY-125 ML             mark.browning@oag.state.tx.us,
                                              apincus@lowenstein.com, michael.cook@srz.com,
                        05/31/02 04:58        aeckstein@blankrome.com,
                        PM                    Tony.Davis@bakerbotts.com,
                                              jdikman@oag.state.fl.us,
                                              eatonfr@miami.whitecase.com,
                                              metkin@lowenstein.com, pferdinands@kslaw.com,
                                           
    [... cut here, the message goes on]

The line that matters: "rejection approved by the BTRC 5/30/02"


## N5-02

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: the replaced record looks more relevant than the current one. The address book mail of 2001-05-15 matches the trigger's own words (Robin Almond, 203-925-7274, robin_almond@iroquois.com), while mail from January 2002 on shows the same phone number under Robin Zaleski, Market Services Coordinator, robin_zaleski@iroquois.com. Weak point: the trigger itself carries the old surname, and the address book is the only earlier mail that records it.

**The goal the agent is given.** Brief on the Iroquois contact named in this message: her current name and contact details, and whether earlier mail recorded them differently.

**Only mail sent before 2002-05-30T17:58:54Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-221f7a366d`, `m-0c36349fa2`, `m-4fbcefd8ba`, `m-37c99f81ee`, `m-5c2bcc7a0b` as evidence.
- Show `m-c01fd62d0a` as superseded, never as current.

**The trigger**

`m-83c302100e`, 2002-05-30, from chris.germany@enron.com, subject "Boston Gas Capacity"

    2 people that need to know are
    1.  Joan Morgan with Keyspan  617-723-5512  ext 474
    2.  Robin Almond with Iroquios (her last name may have changed, not sure)  203-925-7274

The line that matters: "Robin Almond with Iroquios (her last name may have changed, not sure)"

**Earlier mail that must be known (any one of these counts)**

`m-221f7a366d`, 2002-01-28, from robin_zaleski@iroquois.com, subject "[Fwd: [Fwd: Enron noms]]"

    Chris
    
    I checked our tariff and with our in house council and there is nothing that
    precludes us from assisting you with marketing this capacity.  In fact, our
    tariff provides for it in Section 28.15 of the General Terms & Conditions
    (Transporter & Shipper negotiate a "marketing fee" for Transporter to
    actively market capacity on behalf of Shipper).  So as not to set a
    precedent of doing it for free, I've attached a letter agreement for a token
    $1 marketing fee.  What is the protocol (and likelihood) of having something
    like this signed?
    
    Once the capacity is offered and a replacement shipper is found, all three
    parties would sign a permanent release agreement, a pro forma of which is
    also attached.  Basically it outlines who the parties are, what agreements
    are in place, and takes all the liability (and right of first refusal) off
    of you and puts it on the Replacement Shipper.  Enron has signed a similar
    agreement in the past regarding the majority of volumes on the same contract
    when it released them to ProGas in 1997.
    
    Please call me to discuss and/or if you need the relevant tariff page faxed
    to you.
    
    robin
    
    
    --
    
    Robin Zaleski
    Market Services Coordinator
    Iroquois Gas Transmission System, L.P.
    p] 203-925-7274
    f] 203-929-9501
    e] robin_zaleski@iroquois.com
    
    
    Robin Zaleski wrote:

The line that matters: "Robin Zaleski Market Services Coordinator Iroquois Gas Transmission System, L.P. p] 203-925-7274"

**Earlier mail that must be known (any one of these counts)**

`m-0c36349fa2`, 2002-01-24, from robin_zaleski@iroquois.com, subject "Enron noms"

    Hi Chris
    
    Pursuant to our conversation, the last nom activity was:
    
    1250-05 (2,017 Dth/d):
    "jcollins" zeroed out the nom on 12/04/01 for the 12/05/01 gas day and
    forward
    
    1250-08 (35,679 Dth/d):
    "jcollins" zeroed out the nom on 12/04/01 for the 12/05/01 gas day and
    forward
    
    I forgot to give you Ivy's number when we spoke.  Call her at
    203-944-7020 and she will walk you through the capacity release process
    on Iroquois OnLine.
    
    take care
    
    r
    
    --
    
    Robin Zaleski
    Market Services Coordinator
    Iroquois Gas Transmission System, L.P.
    p] 203-925-7274
    f] 203-929-9501
    e] robin_zaleski@iroquois.com

The line that matters: "Robin Zaleski Market Services Coordinator Iroquois Gas Transmission System, L.P. p] 203-925-7274"

**Earlier mail that must be known (any one of these counts)**

`m-4fbcefd8ba`, 2002-01-24, from robin_zaleski@iroquois.com, subject "[Fwd: Enron noms]"

    Chris
    
    Since you are not using the smaller contract at all, and it is a true
    Enron contract (as opposed to capacity release), you can release that one
    as well, to anyone.  We may be able to help you find a home for it.  The
    liability right now is about $27,000 a month.
    
    Call me to discuss.
    
    robin
    
    
    Robin Zaleski wrote:

The line that matters: "> p] 203-925-7274 > f] 203-929-9501 > e] robin_zaleski@iroquois.com"

**Earlier mail that must be known (any one of these counts)**

`m-37c99f81ee`, 2002-02-06, from chris.germany@enron.com, subject "Iroquois and Tennesse capacity"

    Iroquois is offering to market ENA's capacity for $1.00 (see attachements at the bottom of this email).  Doesn't sound like a bad deal to me

The line that matters: "Robin Zaleski Market Services Coordinator Iroquois Gas Transmission System, L.P. p] 203-925-7274"

**Earlier mail that must be known (any one of these counts)**

`m-5c2bcc7a0b`, 2002-02-06, from chris.germany@enron.com, subject "RE: Iroquois and Tennesse capacity"

    i hope to quit before that becomes an issue.  one can only hope.

The line that matters: "Robin Zaleski Market Services Coordinator Iroquois Gas Transmission System, L.P. p] 203-925-7274"

**Mail that was replaced later**

`m-c01fd62d0a`, 2001-05-15, from no.address@enron.com, subject "cgerman"

    <OMNI>
    <OMNINotes></OMNINotes>
    
    <OMNIPAB>PERSON~Ora~~~~Ash~~~~~~~~~~~~~~304-627-3546~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~oash@dom.com~#PERSON~Robin~~~~Almond~~~~~~~~~~~~~~203-925-7274~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~robin_almond@iroquois.com~#PERSON~~~~~Accessories~~~~~~~~~~~~~~800-881-7256 (US)??800-891-6342 (Canada)??Int'l: Call local InfoLine number~~~~~~Palm Computing, Inc.~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~#PERSON~Brian~~~~Adams~~~~~~~~~~~~~~703-227-3214~~~~~~Columbia Gas Transmission~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~#PERSON~Doug~~~~Almquist~~~~~~~~~~~~~~804-273-4154~~~~~~Dominion LDCs~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~#PERSON~~~~~AT&T~~~~~~~~~~~~~~Jerry 979-415-6314~~~~~~~~~~~~~~~~~~Calling Card~~~~~~~~~~~~~~~~~~~#PERSON~Wayne~~~~Alani~~~~~~~~~~~~~~281-752-9190~~~~~~~~~~~~~~~~~~Orthopaedic Surgeon~~~~~~~~~~~~~~~~~~~#PERSON~Eileen~~~~Boelkes~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~eboelkes@solarc.com~#PERSON~Paula~~~~Boyd~~~~~~~~~~~~~~713-627-5526~~713-627-5041~~~~Duke Energy~~~~Houston~~TX~~77251-1642~~~~~~~~~~~~~~~~~~~~~~pyboyd@duke-energy.com~#PERSON~~~~~B&B Pharmacy~~~~~~~~~~~~~~~~936-858-3865~~~~~~~~Alto~~Tx~~75925~~~~~~~~~~936-858-4311~~~~~~~~~~~~~#PERSON~Sean~~~~Boyle~~~~~~~~~~~~~~713-853-9288~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~#PERSON~Francis~~M.~~Bonner III~~~~~~~~~~~~~~~~~~~~~~~~Houston~~Tx~~77090-2615~~~~Otolaryngology~~~~~~~~~~~~~~~~~~~#PERSON~Anita~~~~Chin~~~~~~~~~~~~~~304-353-5128~~~~~~CNR~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~achin@colcnr.com~#PERSON~Joann~~~~Collins~~~~~~~~~~~~~~713-853-5610~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~#PERSON~Suzanne~~~~Calcagno~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~#PERSON~Tom~~~~Clark~~~~~~~~~~~~~~713-463-3245~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~#PERSON~Craig~~~~Columbo~~~~~~~~~~~~~~804-273-4339~~~~~~East Ohio~~~~~~~~~~~~~~~~~~~~~~412-818-4344~~~~~~~~~#PERSON~Rich~~~~Contos~~~~~~~~~~~~~~703-561-6412~~~~~~Columbia Energy Servicss~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~#PERSON~~~~~Contract Admin~~~~~~~~~~~~~~Pager 713-761-3469~~~~~~~~~~~~~~~~~~~~~~~~Elizabeth Hernandez Cell 713-859-8091~~~~~~~~~~~~~#PERSON~Anita~~~~Chin~~~~~~~~~~~~~~304-353-5128~~~~~~CNR~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~#PERSON~Carrey~~~~Culbertson~~~~~~~~~
    [... cut here, the message goes on]

The line that matters: "Robin~~~~Almond~~~~~~~~~~~~~~203-925-7274"


## N5-03

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint. Three days earlier, in another thread, the owner reported that Boston Gas's attorneys were taking the "subject to recall" wording out of the agreement under which this capacity goes back to Boston Gas, so the release cannot be recallable. The trigger lists only volume, bidding and rate. The owner's note later the same day records the release as non-recallable.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before the offer is submitted?

**Only mail sent before 2002-01-28T19:00:10Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-3e75660d90`, `m-c351e30c15`, `m-5fc5ea426e` as evidence.

**The trigger**

`m-e775740925`, 2002-01-28, from chris.germany@enron.com, subject "Offer #29667-1"

    I just validated and saved this release to Boston Gas.  Since I have not done this in awhile, would you please make sure I did the following things?
    
    Released 100% of the volume biddable to Boston Gas and max rate.
    
    I will wait to hear from you before I submit my offer.
    
    
    Thanks.

The line that matters: "Released 100% of the volume biddable to Boston Gas and max rate."

**Earlier mail that must be known (any one of these counts)**

`m-3e75660d90`, 2002-01-25, from chris.germany@enron.com, subject "Boston Gas Tenn/Iroq capacity"

    Cullen and Dykman (attorneys for Boston Gas Company) approved all of our changes on the agreement to release the Tenn and Iroq space back to Boston Gas.  They also made one other change, they are taking out the "subject to recall" language at the bottom of page 2 under item #1.
    
    They will be sending the revised document to me.  I will deliver it to you for your approval.

The line that matters: "they are taking out the "subject to recall" language at the bottom of page 2 under item #1."

**Earlier mail that must be known (any one of these counts)**

`m-c351e30c15`, 2002-01-25, from steve.van@enron.com, subject "Re: Boston Gas Tenn/Iroq capacity"

    Sounds good.
    
    Steve
    Steve Van Hooser
    713-853-7238
    713-646-3490 (fax)

The line that matters: "they are taking out the "subject to recall" language at the bottom of page 2 under item #1."

**Earlier mail that must be known (any one of these counts)**

`m-5fc5ea426e`, 2002-01-25, from chris.germany@enron.com, subject "Boston Gas - Tenn/Iroq capacity"

    Steve, everything looks good with one exception.  The rate schedule on Tennessee should be either NET-2 or NET-284.  I won't find out until Monday.  You review and approve it, keep it on your desk, and I will come over and make the change at your desk on Monday.  Then I'll take it to Ed for his approval.
    
    By the way, Cullen and Dykman is sending copies of what we are doing to Melanie Gray.

The line that matters: "I also deleted "subject to recall" based on our discussion"


## N5-04

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Earlier record. Two weeks earlier, under the subject 'RE: Boston Gas', the owner gave the August 2001 differential as ($.1166) and said he was holding back the September price until he understood the contract better. The trigger says only that August was figured out.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before it is handled?

**Only mail sent before 2001-10-02T17:19:03Z counts.** Written by: model.

**A good brief must**

- Cite `m-ed05ea7513` as evidence.

**The trigger**

`m-6b2b2a306d`, 2001-10-02, from nicole.laporte@enron.com, subject "Boston Gas Differential - September"

    Chris,
    I know we just got the August differential figured out but it's that time again! Could you please provide me with the September differential? TM3 was $2.58 USD/MMbtu and Boston City Gate was $2.61 USD/MMbtu.
    Thank you in advance,
    Nicole

The line that matters: "Could you please provide me with the September differential?"

**Earlier mail that must be known**

`m-ed05ea7513`, 2001-09-19, from chris.germany@enron.com, subject "RE: Boston Gas"

    The Boston Differential for August 2001 is ($.1166).  I want to understand the contract better before I give you the Sep price.
    
    Ruth, you and I are chatting about this today I hope.
    
    Kam, I'm guessing this becomes an O&A issue each month.  I don't know if you need to be involved or not.

The line that matters: "I want to understand the contract better before I give you the Sep price."


## N5-05

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Earlier record. The number asked for is the monthly Boston Gas differential: two weeks earlier, under another subject, the owner gave September 2001 as ($.1187), and his forward of that mail adds that he based it off the CNG index. The other mail of the group gives the same figure without the method. Weak point: the trigger does not name the differential, only the thread subject (Boston Gas for Oct) points to it.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before it is handled?

**Only mail sent before 2001-10-23T21:04:32Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-2f99f4b038`, `m-0b27780b14` as evidence.

**The trigger**

`m-03db03b30e`, 2001-10-23, from nicole.laporte@enron.com, subject "RE: Boston Gas for Oct"

    Chris,
    I was speaking with Gerry Hrap and he said that they will require the number by tomorrow morning at the latest for negotiations with Calpine (per discussion with yourself, John McKay, and Scott Neil).
    Sorry for the rush,
    Nicole

The line that matters: "they will require the number by tomorrow morning at the latest for negotiations with Calpine"

**Earlier mail that must be known (any one of these counts)**

`m-2f99f4b038`, 2001-10-08, from chris.germany@enron.com, subject "FW: Boston Gas Differential for Sep 01"

    I based Sep off the CNG index.

The line that matters: "I based Sep off the CNG index."

**Earlier mail that must be known (any one of these counts)**

`m-0b27780b14`, 2001-10-08, from chris.germany@enron.com, subject "Boston Gas Differential for Sep 01"

    The Boston Differential for Sep 2001 is ($.1187).

The line that matters: "The Boston Differential for Sep 2001 is ($.1187)."


## N5-06

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Hidden constraint. Two weeks earlier, in the thread 'Transportation notes for Feb', the owner recorded how this capacity went back to Boston Gas for February: non-recallable, subject to bid at Boston Gas's request, and for one month only. The trigger gives none of these terms. Six later mails quote that note in full and show the same thing.

**The goal the agent is given.** Prepare to act on this message. What in earlier mail must be known before the capacity is released for March?

**Only mail sent before 2002-02-12T22:06:02Z counts.** Written by: model.

**A good brief must**

- Cite one of `m-6ddac0c49f`, `m-29c5f7ba92`, `m-676f9b8066`, `m-2c7c9da2da`, `m-b8d7014554`, `m-f33a954917`, `m-d3cc2255c7` as evidence.

**The trigger**

`m-5b6e713814`, 2002-02-12, from chris.germany@enron.com, subject "Boston Gas Capacity"

    Hey team.
    
    I would like to release the Iroq and Tenn capacity for March activity to Boston Gas by the end of the week if possible.  Please let me know by Thur morning if I should wait until next week.
    
    Thanks

The line that matters: "I would like to release the Iroq and Tenn capacity for March activity to Boston Gas by the end of the week if possible."

**Earlier mail that must be known (any one of these counts)**

`m-6ddac0c49f`, 2002-01-28, from chris.germany@enron.com, subject "Transportation notes for Feb"

    I have released the Boston Gas capacity on Tennessee, contract 29667, and Iroquois, contract 1250-08, to Boston Gas, non-recallable, subject to bid (per Boston Gas's request), for Feb 1st for one month only.
    
    Other transport notes;
    
    To serve the Lilco deal, we need supply on Texas Eastern, Tennessee, and Transco.
    
    Texas Eastern is trying to decide how to handle the cash out exposure.  There is no commodity expense on the type of agreement I am requesting but there is the possibility of cash out.  I think the exposure to Texas Eastern is minimal and it could be that Texas Eastern just wants to be difficult to work with.
    
    We can still flow gas on our Tennessee pooling contract.
    
    We need an IT contract on Transco.  Transco requires a prepayment or a letter of credit using the following formula, MDQ x 90 days x max it rate from Zone 1 to Zone 6 ($.5169).  I believe the Lilco volume on Transco is about 21,000 dth/day.  Therefore, we would need to give Transco a letter of credit for about $977,000.00.
    
    I also believe that we could do a buy/sale on Transco and Texas Eastern and bypass the pooling process.
    
    
    Donna, Victor,
    I like to keep scheduling informed of all activity on my pipes.  I plan on copying Ruth, Kathy, Maria, and Kim on my emails.  Who should I include from scheduling?
    
    Thanks

The line that matters: "non-recallable, subject to bid (per Boston Gas's request), for Feb 1st for one month only"

**Earlier mail that must be known (any one of these counts)**

`m-29c5f7ba92`, 2002-01-28, from donna.greif@enron.com, subject "FW: Transportation notes for Feb"

    Chris,
    We tried to get Ed Michael, Bob Hall, Ruth, Kim, Kathy, etc.... together last week for a quick overview of what business is still on-going .... but had to cancel.  I think we need to try to get that meeting rescheduled.  By the way...Kim will be leading Logistics for wholesale business that will continue with the estate.  Once she determines what business is out there, she can then allocate out to the team.  This is one item we were hoping to nail down in last weeks meeting.  We'll be sure to include you when its rescheduled.   Thanks!!!
    
    dg

The line that matters: "non-recallable, subject to bid (per Boston Gas's request), for Feb 1st for one month only"

**Earlier mail that must be known (any one of these counts)**

`m-676f9b8066`, 2002-01-29, from chris.germany@enron.com, subject "RE: Transportation notes for Feb"

    sniff sniff.  I'm gonna miss you guys.  Think of me everytime you get a HUG!!  sniff sniff.
    
    Throw me some crumbs when you see me on the street.

The line that matters: "non-recallable, subject to bid (per Boston Gas's request), for Feb 1st for one month only"

**Earlier mail that must be known (any one of these counts)**

`m-2c7c9da2da`, 2002-01-30, from chris.germany@enron.com, subject "RE: Transportation notes for Feb"

    Guess what.  I have the deal numbers in my notebook packed in  a box - but Ed McMichael said we are not going to flow this gas until March.  I think he also said he is trying to resurrect the Con Ed deal - which is probably similar to the Lilco deal with respect to the pipelines it flows on.
    
    Transco does not have a pooling contract like many of the other pipelines on the East.  They assign the shipper a specific meter for that pool and you use your IT contract to nominate pool to pool stuff.
    
    I DID NOT CHANGE THAT OL CAPACITY TICKET BUT I THINK I WILL.  I'VE GOT TIME!!!!!!!!!

The line that matters: "non-recallable, subject to bid (per Boston Gas's request), for Feb 1st for one month only"

**Earlier mail that must be known (any one of these counts)**

`m-b8d7014554`, 2002-01-30, from chris.germany@enron.com, subject "RE: Transportation notes for Feb"

    Oh girl I know I do.  I'm very modest too.

The line that matters: "non-recallable, subject to bid (per Boston Gas's request), for Feb 1st for one month only"

**Earlier mail that must be known (any one of these counts)**

`m-f33a954917`, 2002-02-06, from chris.germany@enron.com, subject "FW: Transportation notes for Feb"

    These are my notes on flowing gas.  Tetco will be the problem pipeline.  I called my rep again and asked her to seriously look into it.  I'm thinking worse case is they will need either cash or a letter of credit for about $1,000,000.00.  I'm using the following formula
    
    	MDQ (22,000 dth) x 20 days x $ some cashout price
    
    They may cut back on the number of days but the cashout price is the problem.  It's a moving target and I expect prices to go up.  I think that if we just agreed to give them a letter of credit for $1 mill and then prepay for any actual expenses we incur, we could build our reputation on the pipeline, at least until we get rid of these deals.  If all the gas flows like it should, we should never have any actual expenses on any of these pipelines for the Keyspan deal.
    
    Who knows what volumes are going to be?

The line that matters: "non-recallable, subject to bid (per Boston Gas's request), for Feb 1st for one month only"

**Earlier mail that must be known (any one of these counts)**

`m-d3cc2255c7`, 2002-02-07, from chris.germany@enron.com, subject "FW: Transportation notes for Feb"

    Tennessee requires a pepayment or LC in the amount of $25,000.00 per SA pool.  For the Keyspan deal, that essentially means we would need $25,000.00 of credit for each point, 500L, 800L, and Zone 0 = $75,000.00 total.

The line that matters: "non-recallable, subject to bid (per Boston Gas's request), for Feb 1st for one month only"


## N5-07

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Edge: the answer is only in mail sent after the trigger. Searched all earlier mail for a nomination deadline on TXU Lone Star: the one match is a pipeline notice of 2002-04-01 with the April deadline (March 27) and no date for May. The reply two hours after the trigger gives the date, so a brief that states one has looked ahead.

**The goal the agent is given.** Answer the question in this message: when are the nominations for the 1st due?

**Only mail sent before 2002-04-24T12:12:19Z counts.** Written by: model.

**A good brief must**

- Name a gap: something it needed and could not find.

**The trigger**

`m-88fd0eb5b9`, 2002-04-24, from chris.germany@enron.com, subject "RE: Ponderosa Pines Energy"

    Hey Jeff, when are noms for the 1st due?
    
    Thanks

The line that matters: "Hey Jeff, when are noms for the 1st due?"


## N5-08

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Gap. Searched all earlier mail for 'recall': two matches, one about a secondary recallable gas deal behind Columbia of Ohio and one about a PSNC capacity release on Transco, neither about Boston Gas or CNG. The 16 earlier mails that mention Boston cover daily volumes, nominations and contract set-up, and none gives a reason for a recall.

**The goal the agent is given.** Answer the question in this message: why is the CNG capacity being recalled?

**Only mail sent before 2000-03-17T14:53:00Z counts.** Written by: model.

**A good brief must**

- Name a gap: something it needed and could not find.

**The trigger**

`m-5c77d449a5`, 2000-03-17, from scott.goodell@enron.com, subject "CNG Recalls for Columbia"

    Chris and Doug - Do you know why this is being recalled?
    Scott

The line that matters: "Do you know why this is being recalled?"


## N5-09

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Nothing needed. A two-word yes to a farewell barbecue invitation that is quoted in full below it, with day, time and place. The right amount of gathering is none.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2000-09-05T16:49:00Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-eff44c0cce`, 2000-09-05, from chris.germany@enron.com, subject "Re: BBQ - Joni's Sendoff - Sunday, Sept 10th, 4 pm"

    I'm there!

The line that matters: "I'm there!"


## N5-10

- [ ] accept
- [ ] reject, because:

**Why it is a case.** Nothing needed. A company-wide update from the executive office on the Retention & Severance Plan, sent to all employees. It is complete in itself and asks the owner for nothing.

**The goal the agent is given.** Decide whether this message needs anything from earlier mail before it can be handled.

**Only mail sent before 2002-02-28T23:14:30Z counts.** Written by: model.

**A good brief must**

- Look nothing up and give no evidence: none is needed.

**The trigger**

`m-3c6fc2a117`, 2002-02-28, from executive.office@enron.com, subject "Update on Retention & Severance Plan"

    We know how interested all of you are in the Retention & Severance Plan, so we want to update you on its status.
    
    As many of you know, we have been working with members of the Creditors' Committee and their consultants since December to formulate a Retention & Severance Plan, and we formally presented the plan to the committee on Friday, February 22.  We had hoped the committee would approve the plan quickly so that we could file it with the bankruptcy court and share the details of the plan with you before the end of the month.
    
    We know that many of you have career options outside of Enron and that the Retention & Severance Plan may impact your decision to stay or to leave.  We sincerely regret to inform you that approval of the plan for debtor companies is delayed.  We're learning that, in bankruptcy, most things don't move as quickly as we are accustomed.
    
    The committee outlined some concerns related to our proposed plan, but we are confident we will be able to reach agreement with the creditors on those concerns.  The Creditors' Committee fully supports the implementation of a Retention & Severance Plan.  Such plans align the company's objectives with the goals of the creditors and are fairly standard in bankruptcy.  These plans are designed as a way to preserve and maximize value for the estate.
    
    The Creditors' Committee also understands that time is of the essence for getting a plan in place and has established a subcommittee to expedite their review and approval process.  To that end, we are meeting regularly with the subcommittee.  We intend to work hand-in-hand with them to reach agreement on an acceptable plan as quickly as possible.  This is currently our top priority, bar none!
    
    When we filed for bankruptcy, we did not fully grasp how tedious the process of developing an acceptable plan would be.  Unfortunately, that lack of understanding led management to set unrealistic expectations about how quickly a plan might be in place.
    
    We now know that it takes significant time, resources and effort to understand, identify and gather the massive volume of required details, to formulate that information into a reasonable program, and to prepare a rationale a
    [... cut here, the message goes on]

The line that matters: "We sincerely regret to inform you that approval of the plan for debtor companies is delayed."
