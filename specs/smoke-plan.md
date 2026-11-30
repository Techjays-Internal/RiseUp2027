# Conduit smoke test plan

## Application Overview

Smoke plan for the Conduit practice app, test environment http://127.0.0.1:4310. Written 2026-12-02. Eight read-only scenarios. No scenario creates, edits, deletes, follows, favorites, reports or posts anything. Facts below were observed on the pages on 2026-12-02. All scenarios assume a fresh browser session from the named seed.

## Test Scenarios

### 1. Smoke: member scenarios

**Seed:** `tests/seed.spec.ts`

#### 1.1. 1. Member signs in and the Global Feed shows a list of articles

**File:** `tests/smoke/global-feed.spec.ts`

**Steps:**
  1. Start from the seed (signed in as smoke-member). Open http://127.0.0.1:4310/.
    - expect: Page title is 'Home | Conduit'.
    - expect: Top navigation shows links 'Home', 'New Article', 'Settings' and 'smoke-member'.
    - expect: Heading 'conduit' (level 1) and the text 'A place to share your knowledge.' are visible.
  2. Look at the feed tabs.
    - expect: Tabs 'Your Feed' and 'Global Feed' are visible.
  3. Look at the article list.
    - expect: 10 article previews are listed, newest first. The first is 'Moderation guidelines' by smoke-moderator, then 'Smoke account check' by smoke-member, then 'Session timeouts' by arjun-sec.
    - expect: Each preview shows an author link, a date, a heart count, a title link, a short description and tags.
    - expect: A 'Popular Tags' heading and tag links including 'testing', 'automation' and 'api' are visible.
    - expect: Page links 1 to 5 are visible.

#### 1.2. 2. A known article opens with its title, text and author

**File:** `tests/smoke/article-detail.spec.ts`

**Steps:**
  1. Start from the seed. Open http://127.0.0.1:4310/. Click the link 'Smoke account check'.
    - expect: URL is http://127.0.0.1:4310/article/smoke-account-check.
    - expect: Page title is 'Smoke account check | Conduit'.
    - expect: Heading level 1 reads 'Smoke account check'.
  2. Read the article header and body.
    - expect: Text 'By' followed by the link 'smoke-member' and '7 April 2026' is shown.
    - expect: Body text reads 'This article belongs to the automation test account. It is read by smoke tests and never changed.'
    - expect: Tag 'automation' is shown.
    - expect: Because smoke-member is the author, the page shows 'Edit Article' and the 'Delete Article' button. Do not click them.

#### 1.3. 3. The known article shows its existing comments, with comment text and author

**File:** `tests/smoke/article-comments.spec.ts`

**Steps:**
  1. Start from the seed. Open http://127.0.0.1:4310/article/smoke-account-check.
    - expect: Heading level 2 'Comments' is visible.
  2. Read the comment list. Do not type in the 'Write a comment' box and do not click 'Post Comment' or the Report control.
    - expect: Exactly 1 comment is listed.
    - expect: Comment text reads 'Thanks, clear rules.'
    - expect: Comment author link reads 'practice-reader' and points to /profile/practice-reader.
    - expect: Comment date reads '25 February 2026'.

#### 1.4. 4. Clicking a tag shows only articles with that tag

**File:** `tests/smoke/tag-filter.spec.ts`

**Steps:**
  1. Start from the seed. Open http://127.0.0.1:4310/. In 'Popular Tags' click the link 'automation'.
    - expect: URL is http://127.0.0.1:4310/?tag=automation.
    - expect: A third feed tab '# automation' is shown and marked as the current tab.
  2. Read the article list.
    - expect: 10 articles are listed and no page links are shown.
    - expect: Every article shows the tag 'automation'. The list includes 'Smoke account check', 'Retrying flaky steps is not a fix', 'Mocking a third-party service', 'Health checks for a test environment', 'Running tests in parallel safely', 'Caching your CI dependencies', 'When to automate a test', 'Test data that cleans up after itself', 'Reading a failed CI run' and 'Why tests become flaky'.
    - expect: Articles seen on the unfiltered feed without the tag, such as 'Moderation guidelines' and 'Session timeouts', are not listed.

#### 1.5. 5. A user's profile page shows their name and their articles

**File:** `tests/smoke/profile.spec.ts`

**Steps:**
  1. Start from the seed (signed in as smoke-member). Open http://127.0.0.1:4310/profile/arjun-sec directly by its address.
    - expect: URL is http://127.0.0.1:4310/profile/arjun-sec.
    - expect: Page title is 'arjun-sec | Conduit'.
    - expect: Heading level 1 reads 'arjun-sec'.
    - expect: Bio text reads 'Application security. Threat models over coffee.'
    - expect: A button 'Follow arjun-sec' is shown and no 'Edit Profile Settings' link is shown (not the member's own profile). Do not click the Follow button.
    - expect: The navigation still shows 'smoke-member' (still signed in).
  2. Look at the profile tabs and the article list.
    - expect: Tabs 'My Articles' and 'Favorited Articles' are shown.
    - expect: Under 'My Articles' exactly 4 articles are listed, newest first, each with author link 'arjun-sec':
    - expect: 'Session timeouts', 5 April 2026, description 'What happens after 30 minutes?', tags 'security', 'testing'.
    - expect: 'Rate limits and brute force', 16 March 2026, description 'How many tries before a lock?', tag 'security'.
    - expect: 'Secrets in CI', 28 February 2026, description 'Names in the file, values in the store', tags 'security', 'ci'.
    - expect: 'Threat modelling a login page', 12 February 2026, description 'What could go wrong, and who would try', tags 'security', 'testing'.

#### 1.6. 6. The Your Feed tab loads for the signed-in member

**File:** `tests/smoke/your-feed.spec.ts`

**Steps:**
  1. Start from the seed. Open http://127.0.0.1:4310/. Click the tab 'Your Feed'.
    - expect: URL is http://127.0.0.1:4310/?feed=yours.
    - expect: The 'Your Feed' tab is marked as the current tab; 'Global Feed' is not.
  2. Read the article list.
    - expect: 10 article previews are listed.
    - expect: The first is 'Testing time zones' by tom-tests. The list also includes 'Pair testing with a developer' by practice-author and 'Writing acceptance criteria testers can use' by tom-tests.
    - expect: Every article is by tom-tests or practice-author.

#### 1.7. 8. A member opens the Moderation page by its address and is blocked

**File:** `tests/smoke/moderation-blocked.spec.ts`

**Steps:**
  1. Start from the seed (smoke-member). Confirm the top navigation has no Moderation link (links: 'Home', 'New Article', 'Settings', 'smoke-member').
    - expect: No link named 'Moderation' is in the navigation.
  2. Type http://127.0.0.1:4310/moderation in the address bar and press Enter.
    - expect: Page title is 'Moderation | Conduit'.
    - expect: Heading level 1 reads 'Moderation'.
    - expect: An alert reads 'You do not have access to this page. Only moderators can see it.'
    - expect: No reported comments, comment text or Report items are shown on the page.
    - expect: The navigation still shows 'smoke-member' (still signed in).

### 2. Smoke: moderator scenario

**Seed:** `tests/seed.role2.spec.ts`

#### 2.1. 7. Moderator signs in and the Moderation page shows the reported comments list

**File:** `tests/smoke/moderation-list.role2.spec.ts`

**Steps:**
  1. Start from the seed (signed in as smoke-moderator, Playwright project chromium-role2). Open http://127.0.0.1:4310/. Do not log in or type any password.
    - expect: Page title is 'Home | Conduit'.
    - expect: Top navigation shows links 'Home', 'New Article', 'Moderation', 'Settings' and 'smoke-moderator'.
    - expect: The 'Moderation' link points to /moderation.
  2. Click the top navigation link 'Moderation'.
    - expect: URL is http://127.0.0.1:4310/moderation.
    - expect: Page title is 'Moderation | Conduit'.
    - expect: Heading level 1 reads 'Moderation'.
    - expect: No 'You do not have access to this page' alert is shown.
    - expect: The navigation still shows 'smoke-moderator'.
  3. Read the reported comments section. Do not click anything in it other than reading; the article links are not needed.
    - expect: Heading level 2 reads 'Reported comments (4)'.
    - expect: A table has the column headers 'Comment', 'Author', 'Article', 'Reports' and 'Reasons'.
    - expect: Exactly 4 rows are listed, in this order.
    - expect: Row 1: comment 'BUY CHEAP FOLLOWERS NOW at followers-shop.example', author 'kofi-data', article link 'Your first end-to-end test' (/article/your-first-end-to-end-test), reports '3', reasons 'spam'.
    - expect: Row 2: comment 'Visit my site for free test tools!!! tools-free.example', author 'arjun-sec', article link 'What an API test should check' (/article/what-an-api-test-should-check), reports '2', reasons 'other, spam'.
    - expect: Row 3: comment 'This is useless, who writes this.', author 'mei-ci', article link 'Reading a failed CI run' (/article/reading-a-failed-ci-run), reports '2', reasons 'rude'.
    - expect: Row 4: comment 'Anyone watching the match tonight?', author 'noor-ux', article link 'Threat modelling a login page' (/article/threat-modelling-a-login-page), reports '1', reasons 'off-topic'.
    - expect: No report date is shown. No action buttons (approve, reject, dismiss, resolve, hide or similar) are present in the list rows.
