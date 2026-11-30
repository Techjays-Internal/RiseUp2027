# Conduit Smoke Test Plan

## Application Overview

Seven read-only smoke tests of the Conduit practice app (baseURL from config, http://127.0.0.1:4310). Member session is smoke-member (seed tests/seed.spec.ts). Moderator session (role 2) is smoke-moderator (seed tests/seed.role2.spec.ts, project chromium-role2), used in scenario 5. No scenario creates, edits or deletes data.

## Test Scenarios

### 1. Smoke tests

**Seed:** `tests/seed.spec.ts`

#### 1.1. 1. Member login: Verify the member can log in and access the home page

**File:** `tests/smoke/member-login.spec.ts`

**Steps:**
  1. Session: member (saved by tests/auth.setup.ts; no credentials typed in the test). Start address: /. Open /.
    - expect: Page title is 'Home | Conduit'
  2. In the 'Main' navigation, find getByRole('link', { name: 'smoke-member' }) and getByRole('link', { name: 'Settings' })
    - expect: Both links are visible
    - expect: The link 'smoke-member' points to /profile/smoke-member
  3. Check getByRole('link', { name: 'New Article' }) and getByRole('link', { name: 'Home' })
    - expect: Both are visible, so the signed-in menu is shown

#### 1.2. 2. Global Feed: Verify the Global Feed displays a list of articles

**File:** `tests/smoke/global-feed.spec.ts`

**Steps:**
  1. Session: member. Start address: /. Click getByRole('link', { name: 'Global Feed' }).
    - expect: Address stays at /
  2. Look at the 'Articles' region (getByRole('region', { name: 'Articles' })) and its article elements (getByRole('article')).
    - expect: At least one article is listed (10 seen on page 1)
    - expect: Each article shows an author link, a date, a title link (level 2 heading) and a short description

#### 1.3. 3. Article details and comments: Verify a member can open an article and see its title, author, and comments

**File:** `tests/smoke/article-details-comments.spec.ts`

**Steps:**
  1. Session: member. Start address: /article/your-first-end-to-end-test (matches tests/ui/article-comments.spec.ts). Open it.
    - expect: Page title is 'Your first end-to-end test | Conduit'
  2. Check getByRole('heading', { name: 'Your first end-to-end test', level: 1 })
    - expect: Title is visible
  3. Check getByRole('link', { name: 'practice-author' }) in the article header
    - expect: Author link is visible and points to /profile/practice-author
  4. Check getByRole('heading', { name: 'Comments' }) and the comment list items below it
    - expect: Comments section is visible
    - expect: At least one comment is shown with text and an author link (no fixed count, no fixed text)

#### 1.4. 4. Pagination: Verify the member can move between feed pages and see different articles

**File:** `tests/smoke/pagination.spec.ts`

**Steps:**
  1. Session: member. Start address: /. Note the titles of the article headings (level 2) in the Articles region.
    - expect: Page 1 lists articles and getByRole('navigation', { name: 'Pages' }) shows links '1' to '5'
  2. Click getByRole('navigation', { name: 'Pages' }).getByRole('link', { name: '2' }).
    - expect: Address becomes /?page=2
    - expect: A list of articles is shown
  3. Compare the page 2 titles with the page 1 titles.
    - expect: The titles on page 2 differ from those on page 1 (no title appears on both)
  4. Click link '1' in the Pages navigation.
    - expect: Address becomes /?page=1 and the first-page titles are shown again

#### 1.5. 5. Moderator access: Verify a moderator can open the Moderation page and see reported comments

**File:** `tests/smoke/moderator-access.role2.spec.ts`

**Steps:**
  1. Session: moderator (seed tests/seed.role2.spec.ts, project chromium-role2; no credentials typed in the test). Start address: http://127.0.0.1:4310/ (Home page, page title 'Home | Conduit').
    - expect: The page title is 'Home | Conduit'.
    - expect: The top menu (`getByRole('navigation', { name: 'Main' })`) shows the links 'Home', 'New Article', 'Moderation', 'Settings' and 'smoke-moderator'.
    - expect: The login page is not shown, and the signed-in user name is 'smoke-moderator'.
  2. Click the menu link `getByRole('link', { name: 'Moderation', exact: true })`. Do not type the address.
    - expect: The address becomes http://127.0.0.1:4310/moderation.
    - expect: The page title is 'Moderation | Conduit'.
    - expect: `getByRole('heading', { name: 'Moderation', level: 1 })` is visible.
    - expect: The text 'You do not have access to this page. Only moderators can see it.' is not shown.
  3. Look at the reported comments section: `getByRole('heading', { name: /^Reported comments \(\d+\)$/, level: 2 })`.
    - expect: The heading is visible and shows a number in brackets (do not check a fixed number).
    - expect: The table below it has these column headers: `getByRole('columnheader', { name: 'Comment' })`, 'Author', 'Article', 'Reports', 'Reasons'.
    - expect: The table has at least one data row.
    - expect: The number of data rows is the same as the number in the heading.
  4. Look at one data row of the reported comments table (for example the first row, `getByRole('row').nth(1)` inside that section).
    - expect: Comment cell: the text of the reported comment (not empty).
    - expect: Author cell: a username, as plain text (for example 'kofi-data').
    - expect: Article cell: a link to an article, with address like /article/<slug> (for example 'Your first end-to-end test' going to /article/your-first-end-to-end-test).
    - expect: Reports cell: a whole number of 1 or more.
    - expect: Reasons cell: one or more reasons as text, split by commas (for example 'spam' or 'other, spam').
  5. Check that every data row of the reported comments table has the same structure as in step 4.
    - expect: Each row has a non-empty comment, an author, an article link that starts with /article/, a report count of 1 or more, and at least one reason.
    - expect: No button or form is used in this scenario. Nothing is clicked in the rows (no Approve, Reject, Delete, Dismiss or Ban).
  6. Read only: look at the Users section on the same page (`getByRole('heading', { name: /^Users \(\d+\)$/, level: 2 })`).
    - expect: The heading is visible with a number in brackets.
    - expect: The table has column headers 'Username', 'Role', 'Articles', 'Comments', 'Joined'.
    - expect: The signed-in user 'smoke-moderator' is listed with the role 'moderator'.
    - expect: The page address stays http://127.0.0.1:4310/moderation and the data is not changed.

#### 1.6. 6. Member access restriction: Verify a normal member cannot access the Moderation page

**File:** `tests/smoke/member-restriction.spec.ts`

**Steps:**
  1. Session: member. Start address: /. Look in the 'Main' navigation and the footer for a Moderation link.
    - expect: No Moderation link is present (links seen: Home, New Article, Settings, smoke-member)
  2. Open /moderation directly.
    - expect: Page title is 'Moderation | Conduit'; the address stays /moderation (no redirect)
    - expect: getByRole('heading', { name: 'Moderation', level: 1 }) is visible
    - expect: getByRole('alert') shows 'You do not have access to this page. Only moderators can see it.'
    - expect: No reported comments are shown

#### 1.7. 7. API authentication: Verify an invalid API token returns a 401 Unauthorized response

**File:** `tests/smoke/api-auth.spec.ts`

**Steps:**
  1. Session: none. Start address: no page (API request using the request fixture, baseURL from config). The openapi.yaml lists GET /api/user with a 401 response and the header 'Authorization: Token <token>'. Not run in the browser.
    - expect: Endpoint GET /api/user is documented as requiring sign-in
  2. Send a GET to /api/user with the header Authorization: 'Token invalid-token-for-test' (fake value). Send no POST, PUT or DELETE.
    - expect: Response status is 401
    - expect: The body is an error object as described in /openapi.yaml

## Scenarios not completed

- Scenario 7 (API authentication): not run. The endpoint GET /api/user and its 401 response were read from /openapi.yaml only.
