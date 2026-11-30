# W1D4 picks: 2 UI journeys instead of API

Why UI, not API: no API docs yet, Dev holds real business data in API answers, and login is Microsoft SSO.

## Picks
1. QA email details: Verify that a known synthetic email opens with the correct subject and email details, ensuring users can review the original invitation. (Smoke pick 4; page /#card/3662, QA-R1.) Writes: nothing.
2. QA project details: Verify extracted project information and screening reasons against confirmed synthetic expected values, ensuring users have accurate information for bidding decisions. (Smoke pick 5; page /#project/1704, QA-R1.) Writes: nothing.

## After coaching
- First picks were Today category switching and Today content validation. They duplicate today-tabs, today-page and today-empty-state, so they were replaced with two smoke picks that had no test yet.
