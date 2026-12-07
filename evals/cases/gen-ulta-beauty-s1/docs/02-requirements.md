# Requirements: Review Summary Assistant (Draft v0.2)

## 1. Purpose
Help merchandisers understand customer review themes without reading every review.

## 2. Functional requirements
- FR1: Generate a summary for any SKU or category on request.
- FR2: Highlight top 5 positive and top 5 negative themes with example counts.
- FR3: Send a weekly digest every Monday at 8:00 AM Central.
- FR4: Support skincare in the pilot, then expand to makeup and haircare.

## 3. Data retention constraints
- DR1: Raw review text is deleted after 30 days.
- DR2: Reviewer usernames and emails are never stored by the assistant.
- DR3: Generated summaries are retained for 2 years.
- DR4: Deletion must be logged for audit.

## 4. Non-functional
- NFR1: Summaries returned within 20 seconds.
- NFR2: Access limited to the merchandising team via company single sign-on.

## 5. Out of scope
- Responding to customers, sentiment scoring of individual reviewers.
