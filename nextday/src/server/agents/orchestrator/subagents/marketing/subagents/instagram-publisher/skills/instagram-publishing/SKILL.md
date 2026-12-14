---

name: instagram-publishing
description: Step-by-step procedure for publishing one approved photo post to Instagram through the Composio Instagram tools.
allowed-tools: prepare_instagram_image INSTAGRAM_GET_USER_INFO INSTAGRAM_POST_IG_USER_MEDIA INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH INSTAGRAM_GET_IG_MEDIA record_publish_result
---

# Publishing a photo post

Instagram publishing is two steps: create a media container, then publish it.

## How to call tools

Every tool here is an application function: return the call and wait for its result. Never try to run a
tool yourself, and never call a tool that is not in your list.

## 1. Prepare

- Call `prepare_instagram_image` with the approved post id.
- It returns `ig_user_id` (may be null), `caption`, `alt_text` and `image_file`.
- If `ig_user_id` is null, call `INSTAGRAM_GET_USER_INFO` with no arguments and use its `id`.
- If `ready` is false, stop and call `record_publish_result` with `published: false` and the error.

## 2. Create the container

Call `INSTAGRAM_POST_IG_USER_MEDIA` with:

- `ig_user_id`
- `image_file`: pass the object from step 1 exactly as returned
- `caption`: exactly as returned (do not edit it)
- `alt_text`

The response contains the container id (`id`).

## 3. Publish

Call `INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH` with `ig_user_id` and `creation_id` = the container id.
Leave `max_wait_seconds` at its default so the tool waits until the container is ready.
The response contains the published media id.

## 4. Link (optional)

Call `INSTAGRAM_GET_IG_MEDIA` with the media id and `fields: "permalink"` to get the post link.

## 5. Record

Call `record_publish_result` once:

- success: `published: true`, `media_id`, `permalink` if you have it
- failure: `published: false`, `error` with the tool's message

## Rules

- Never publish twice. Never retry a failed publish more than once.
- Only Business or Creator Instagram accounts can publish. If a tool says the account type is wrong,
  report that clearly.
