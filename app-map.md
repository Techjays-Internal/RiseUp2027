# Conduit app map

Explored on 2 December 2026, in the test environment at `http://127.0.0.1:4310`.
Signed in as the test account **smoke-member** (member role).
I only looked at pages and followed normal page links. I did not fill in or submit any form, and I did not click any button that changes data.

**About the "Role" line:** I could only sign in as a member. The second role (moderator) has no saved session, because `TEST_USER_2` is not set up. So for each page, "Member" is what I saw, and "Moderator" is not checked.

## Menu (on every page)

The top bar has these links: **conduit** (logo, goes to `/`), **Home** (`/`), **New Article** (`/editor`), **Settings** (`/settings`) and **smoke-member** (`/profile/smoke-member`).
The footer says "Conduit practice app, test environment" and links to `/openapi.yaml` (the API docs).
As a member, the menu has no link to a moderation page.

---

## 1. Home: Global Feed

- **Address:** `/`
- **What it shows:** The "conduit" banner ("A place to share your knowledge."). There are two feed tabs: "Your Feed" and "Global Feed". It shows a list of 10 article previews, each with author, date, ♥ count, title, short description and tags. There are page links 1–5 and a "Popular Tags" list (testing, automation, api, quality, ci, accessibility, security, data, monitoring, playwright, release, bugs, community, payments).
- **Main actions:** switch feed tab, open an article, open an author profile, filter by tag, change page.
- **Role:** Member: yes. Moderator: not checked.

## 2. Home: Your Feed

- **Address:** `/?feed=yours`
- **What it shows:** The same layout as the Global Feed. It lists only articles by authors that smoke-member follows (for example tom-tests and practice-author). There are 2 page links.
- **Main actions:** open an article, open an author profile, filter by tag, change page.
- **Role:** Member: yes. Moderator: not checked.

## 3. Home: tag filter

- **Address:** `/?tag=testing` (each Popular Tag opens `/?tag=<tag>`)
- **What it shows:** The same layout as the Global Feed, plus a third tab "# testing". It lists only articles with that tag.
- **Main actions:** open an article, switch tab, pick another tag, change page.
- **Role:** Member: yes. Moderator: not checked.

## 4. Home: Global Feed, page 2

- **Address:** `/?page=2` (pages 1–5 follow the same pattern)
- **What it shows:** The next 10 articles (for example "Mocking a third-party service" and "Rate limits and brute force"). Page "2" is marked as the current page.
- **Main actions:** open an article, change page.
- **Role:** Member: yes. Moderator: not checked.

## 5. Article (written by someone else)

- **Address:** `/article/<slug>`, for example `/article/rate-limits-and-brute-force`
- **What it shows:** The title (h1), the author link and date, the article body, tags, and the author and date again below the body. A "Comments" section has a "Write a comment" box, a "Post Comment" button and a list of comments. Each comment shows its text, author link, date and a "Report" control with the reasons Spam, Rude, Off-topic and Other.
- **Main actions:** Follow \<author\>, Favorite Article (n), write and post a comment, report a comment, open the author or commenter profiles. (I did not click any of these.)
- **Role:** Member: yes. Moderator: not checked.

## 6. Profile of another user

- **Address:** `/profile/<username>`, for example `/profile/arjun-sec`
- **What it shows:** The username (h1), a short bio ("Application security. Threat models over coffee.") and a "Follow arjun-sec" button. It has two tabs, "My Articles" and "Favorited Articles", and shows that user's articles (4 for arjun-sec).
- **Main actions:** Follow the user, switch tab, open an article.
- **Role:** Member: yes. Moderator: not checked.

## 7. Favorited Articles of another user

- **Address:** `/profile/<username>/favorites`, for example `/profile/arjun-sec/favorites`
- **What it shows:** The same profile header and tabs, and the articles this user marked as favorite (1 for arjun-sec: "Secrets in CI").
- **Main actions:** Follow the user, switch tab, open an article.
- **Role:** Member: yes. Moderator: not checked.

## 8. My profile

- **Address:** `/profile/smoke-member` (menu link "smoke-member")
- **What it shows:** The username, the bio "Automation test account. Do not use for people." and an "Edit Profile Settings" link (no Follow button). There are "My Articles" and "Favorited Articles" tabs. It shows one article: "Smoke account check".
- **Main actions:** go to Settings, switch tab, open an article.
- **Role:** Member: yes (own profile). Moderator: not checked.

## 9. My own article (owner view)

- **Address:** `/article/smoke-account-check`
- **What it shows:** The same layout as page 5, but the author area shows **Edit Article** and **Delete Article** instead of Follow and Favorite. The body text says the article "is read by smoke tests and never changed". It has 1 comment ("Thanks, clear rules." by practice-reader) with a Report control.
- **Main actions:** Edit Article (link), Delete Article (button, not clicked), write and post a comment, report a comment.
- **Role:** Member: yes, only on articles they wrote. Moderator: not checked.

## 10. Edit Article

- **Address:** `/editor/<slug>`, for example `/editor/smoke-account-check`
- **What it shows:** The heading "Edit Article" and a form filled with the article's current values. The fields are Title, "What's this article about?", "Write your article" and Tags (with the hint "Separate tags with commas."). There is a "Publish Article" button.
- **Main actions:** change the fields and click Publish Article. (I did not type in the form or submit it.)
- **Role:** Member: yes, reached from their own article. Moderator: not checked.

## 11. New Article

- **Address:** `/editor` (menu link "New Article")
- **What it shows:** The heading "New Article" and the same form as page 10, but empty, with a "Publish Article" button.
- **Main actions:** fill in the form and click Publish Article. (I did not do this.)
- **Role:** Member: yes. Moderator: not checked.

## 12. Settings

- **Address:** `/settings` (menu link "Settings", or "Edit Profile Settings" on my profile)
- **What it shows:** The heading "Your Settings". It has a form with "URL of profile picture" (empty), Username, "Short bio about you", Email (the test account's `conduit.test` address) and "New Password" (empty). Below the form are an "Update Settings" button and an "Or click here to logout." button.
- **Main actions:** Update Settings, Logout. (I did not click either one.)
- **Role:** Member: yes (own account). Moderator: not checked.

## 13. My Favorited Articles

- **Address:** `/profile/smoke-member/favorites`
- **What it shows:** My profile header and tabs, and the 2 articles smoke-member marked as favorite: "What an API test should check" and "How to write a good bug report".
- **Main actions:** switch tab, open an article, go to Settings.
- **Role:** Member: yes. Moderator: not checked.

## 14. Moderator's profile (seen as a member)

- **Address:** `/profile/smoke-moderator`
- **What it shows:** The username, the bio "Automation test account. Do not use for people.", a "Follow smoke-moderator" button, the two tabs and 1 article ("Moderation guidelines"). Nothing on the page shows that this user is a moderator.
- **Main actions:** Follow the user, switch tab, open an article.
- **Role:** Member: yes. Moderator: not checked.

## 15. Moderation guidelines article (seen as a member)

- **Address:** `/article/moderation-guidelines`
- **What it shows:** An article page like page 5. The body says: "Moderators review reported comments every day. Spam is removed, rude comments get a warning, and off-topic comments are moved." It has no comments.
- **Main actions:** Follow the author, Favorite Article, write and post a comment.
- **Role:** Member: yes. Moderator: not checked.

---

## Not reached

- **A moderation page (for moderators):** The member menu has no link to one, so I could not follow a link there. The API docs list `/api/moderation/reports` and `/api/moderation/users`, so a moderator view may exist. To see it, I need a moderator session (the second role is not set up).
- **Logout:** This is a button on Settings. It was not clicked, because the rules say not to.
- **The `/openapi.yaml` footer link, feed pages 3–5 and the other tag filters:** I did not open these because of the 15-page limit. The feed pages and tag filters use the same layout as pages 3 and 4.

## Journeys not covered

- **Journey 3: a moderator reviews reported comments.** This map does not cover it. Claude could not map the Moderation page, because Claude was signed in only as a member. Next step: set up the moderator login, then map this page.
