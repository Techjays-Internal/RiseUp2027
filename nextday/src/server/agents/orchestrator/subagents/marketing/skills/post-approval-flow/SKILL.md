---

name: post-approval-flow
description: How the marketing lead publishes a post that is approved, either by the owner on the Marketing page or automatically in auto mode.
allowed-tools: instagram_publisher
---

# Publishing an approved post

A post is approved in one of two ways:

- the owner pressed **Approve & publish** on the Marketing page (the approved post id is in your instructions), or
- auto mode is on and `save_post_draft` just auto-approved it.

1. If no post is approved, don't publish. Report that the draft is waiting for the owner's approval.
2. Call `instagram_publisher` once, with the post id and the instruction to publish it exactly as saved.
3. Report the result: live (with link) or the plain reason it failed.
4. Never change the caption or image after approval.
