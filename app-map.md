# Conduit application map

- Date: 2 Dec 2026
- App address: `http://127.0.0.1:4310` (footer says "Conduit practice app, test environment")
- Explored as: `smoke-member` (saved login session, role: member)
- Method: only opened pages and followed menu and page links. No form was submitted. Nothing was created, changed or deleted.
- Pages explored: 15 (limit reached)

## Menu (top bar, on every page)

| Link | Address |
|---|---|
| conduit (logo) | `/` |
| Home | `/` |
| New Article | `/editor` |
| Settings | `/settings` |
| smoke-member | `/profile/smoke-member` |

Footer: text "Conduit practice app, test environment", and a link `openapi.yaml` (API docs).

---

## 1. Home – Global Feed
- **Address:** `/`
- **Shows:** Banner "conduit – A place to share your knowledge." Feed tabs "Your Feed" and "Global Feed". A list of 10 articles. Each one shows the author link, date, like count (♥), title link, short description and tags. Page links 1–5. Side box "Popular Tags" with 14 tags.
- **Main actions:** Switch feed tab, open an article, open an author profile, filter by tag, go to another page.
- **Role:** Member (signed in).

## 2. Home – Your Feed
- **Address:** `/?feed=yours`
- **Shows:** The same layout as Home. It lists only articles from authors the member follows (for example tom-tests and practice-author).
- **Main actions:** Open an article, open an author profile, switch back to Global Feed.
- **Role:** Member (signed in).

## 3. Home – filtered by tag
- **Address:** `/?tag=testing` (one address per tag: `/?tag=<tag>`)
- **Shows:** A third feed tab "# testing", and only the articles with that tag.
- **Main actions:** Open an article, pick another tag, switch feed tab.
- **Role:** Member (signed in).

## 4. Home – Global Feed, page 2
- **Address:** `/?page=2`
- **Shows:** The next 10 articles in the Global Feed.
- **Main actions:** Open an article, go to another page.
- **Role:** Member (signed in).

## 5. Home – Global Feed, page 5 (last page)
- **Address:** `/?page=5`
- **Shows:** The last 8 articles in the Global Feed.
- **Main actions:** Open an article, go to another page.
- **Role:** Member (signed in).

## 6. New Article (editor)
- **Address:** `/editor`
- **Shows:** Heading "New Article". Fields: "Title", "What's this article about?", "Write your article", "Tags". Button "Publish Article".
- **Main actions:** Write and publish an article (not used in this exploration).
- **Role:** Member (signed in).

## 7. Settings
- **Address:** `/settings`
- **Shows:** Heading "Your Settings". Fields: "URL of profile picture", "Username", "Short bio about you", "Email", "New Password". Button "Update Settings". Button "Or click here to logout."
- **Main actions:** Change profile settings, log out (neither was used in this exploration).
- **Role:** Member (signed in), own account only.
- **Note:** The field values were not copied into this map.

## 8. My profile – My Articles
- **Address:** `/profile/smoke-member`
- **Shows:** Username "smoke-member", bio "Automation test account. Do not use for people.", link "Edit Profile Settings". Tabs "My Articles" and "Favorited Articles". List of the member's own articles (1 article: "Smoke account check").
- **Main actions:** Open own article, go to Settings, switch tab.
- **Role:** Member (signed in), own profile.

## 9. My profile – Favorited Articles
- **Address:** `/profile/smoke-member/favorites`
- **Shows:** The same profile header. List of articles the member liked (2 articles: "What an API test should check", "How to write a good bug report").
- **Main actions:** Open an article, switch tab.
- **Role:** Member (signed in), own profile.

## 10. Article – written by the member
- **Address:** `/article/smoke-account-check` (pattern: `/article/<slug>`)
- **Shows:** Title (heading level 1), "By smoke-member" and date, article text, tags. Link "Edit Article" and button "Delete Article" (top and bottom). Section "Comments" with the field "Write a comment", button "Post Comment", and a comment list. Each comment shows text, author link, date and a "Report" choice (Spam, Rude, Off-topic, Other).
- **Main actions:** Edit article, delete article, post a comment, report a comment (none were used in this exploration).
- **Role:** Member (signed in), author of the article. Edit and Delete appear only for the author.

## 11. Edit Article
- **Address:** `/editor/smoke-account-check` (pattern: `/editor/<slug>`)
- **Shows:** Heading "Edit Article". The same fields as New Article, filled with the article's content. Hint "Separate tags with commas." Button "Publish Article".
- **Main actions:** Save changes to the article (not used in this exploration).
- **Role:** Member (signed in), author of the article.

## 12. Article – written by another author
- **Address:** `/article/your-first-end-to-end-test`
- **Shows:** Title, "By practice-author" and date, button "Unfollow practice-author" (or "Follow …"), button "Favorite Article (2)", article text, tags. Section "Comments" with the comment field, "Post Comment" button and a list of 3 comments with a "Report" choice on each.
- **Main actions:** Follow or unfollow the author, favorite the article, post a comment, report a comment (none were used in this exploration).
- **Role:** Member (signed in). No Edit or Delete for articles of other authors.

## 13. Another author's profile
- **Address:** `/profile/practice-author` (pattern: `/profile/<username>`)
- **Shows:** Username, bio "I write about testing and quality.", button "Unfollow practice-author". Tabs "My Articles" and "Favorited Articles". List of the author's articles.
- **Main actions:** Follow or unfollow, open an article, switch tab.
- **Role:** Member (signed in).

## 14. Moderator's profile
- **Address:** `/profile/smoke-moderator`
- **Shows:** Username "smoke-moderator", bio "Automation test account. Do not use for people.", button "Follow smoke-moderator". Tabs "My Articles" and "Favorited Articles". 1 article: "Moderation guidelines".
- **Main actions:** Follow, open an article, switch tab.
- **Role:** Member (signed in). This is a public profile. No moderator-only page was seen.

## 15. API docs (footer link)
- **Address:** `/openapi.yaml`
- **Shows:** Not a web page. The browser downloads the file `openapi.yaml`. The footer says the API follows the RealWorld spec.
- **Main actions:** Download the API description.
- **Role:** Any visitor with the link.

## 16. Moderation
- **Address:** Not known. No link to this page was shown to the member.
- **Shows:** Reported comments (from the tester; not seen in this exploration).
- **Main actions:** Not seen in this exploration.
- **Role:** Moderator only. The member (`smoke-member`) cannot access the Moderation page. A moderator role is required to view reported comments.

---

## Address patterns

| Pattern | Page |
|---|---|
| `/` | Home, Global Feed |
| `/?feed=yours` | Home, Your Feed |
| `/?tag=<tag>` | Home, filtered by tag |
| `/?page=<n>` | Home, page n (1–5) |
| `/article/<slug>` | Article with comments |
| `/editor` | New Article |
| `/editor/<slug>` | Edit Article (author only) |
| `/settings` | Settings |
| `/profile/<username>` | Profile, My Articles |
| `/profile/<username>/favorites` | Profile, Favorited Articles |
| `/openapi.yaml` | API description (file download) |

## Not explored

- Login and sign-up pages: there are no links to them while signed in.
- Pages for other roles (for example a moderator): the test user is a member, and no moderator link was shown.
- Other articles, tags, feed pages 3–4, other profiles' Favorited Articles tabs: they use the same patterns as above. They were left out because of the 15-page limit.
