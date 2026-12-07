---

name: instagram-campaign-planning
description: How the marketing lead turns a final brief into a reviewed Instagram post using the writer, designer and verifier.
allowed-tools: content_writer image_generator verifier load_post save_post_draft
---

# Creating an Instagram post

The brief is final: the owner settled every detail before the campaign started. Never ask questions or wait.

## 1. Write the team brief

Goal, subject, every confirmed fact (offer, items, exclusions, dates, times) word for word, audience, language
and tone from the business profile, and anything the owner insisted on. Creative choices (hook, wording,
hashtags, layout, colours) are the team's call. If a fact is missing, the post leaves it out; never invent it.
For a revision, call `load_post` with the post id first and brief only the changes.

## 2. Produce

1. `content_writer` with the brief.
2. `image_generator` with the brief plus the caption's headline, so image and caption match.

## 3. Review loop (max 2 rounds)

1. `verifier` with the brief.
2. If it rejects, send each issue to the owner of that part (copy → writer, image → designer), then verify again.
3. After 2 failed rounds, stop and report the open issues.

## 4. Save, then follow the publish mode

Call `save_post_draft`.

- **approval mode:** stop. Report that the draft is waiting for the owner's approval on the Marketing page.
- **auto mode:** the draft is auto-approved. Use the `post-approval-flow` skill to publish it now.
