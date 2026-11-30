Change tests/ui/article-comments.spec.ts:

The test should not expect exactly 3 comments or fixed comment text. If a developer adds another comment, the test will fail even though the app is working correctly.

Instead, check that the comments section is visible and at least one comment is displayed.

The test must still only read. Run it again.
