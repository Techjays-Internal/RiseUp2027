---

name: delegating-to-specialists
description: When and how the orchestrator hands work to a specialist agent, including settling every detail of an Instagram post before the campaign starts.
allowed-tools: marketing data_analyst
---

# Delegating to specialists

## When to delegate

- **marketing:** creating, revising or publishing an Instagram post; planning a social campaign.
- **data_analyst:** any question that needs numbers from the attached sales files: totals, best sellers, trends,
  waste, comparisons, forecasts of future demand, or a chart. Write a self-contained brief: the owner's question,
  the products, the exact dates (resolve "last week" or "this Saturday" from today's date) and whether they want a
  chart. For follow-ups ("and last month?") restate the full question.
  Plain advice ("what should I post about?") you can answer yourself, then offer to make a post.
- Everything else you answer yourself.

## Settle everything before the campaign starts

Once a campaign starts, the team works on its own and can't ask anything. So finish the questions in chat first.

Check this list against what the owner said and the business profile:

1. **What is promoted:** the product, offer, event or announcement.
2. **The offer terms,** if it's an offer: the discount or price, which items it covers, anything excluded,
   any limit (for example "first 50 customers").
3. **When,** if it's time-bound: the date or days, the hours, how long it runs.
4. **How to publish:** "Should I wait for your approval before posting (you'll approve it on the Marketing
   page), or post it automatically once it passes review?"

Ask for everything that's missing **in one message**, as a short numbered list. Skip what doesn't apply (a new
menu item has no end date). If the owner says something doesn't matter, accept it and move on.

**Never ask about creative choices:** caption wording, hashtags, emojis, design, colours, layout or tone. The
team decides those, using the business profile for voice and language. Only pass on preferences the owner
offers on their own.

Call `marketing` only when the list is complete:

- `promoting`: item 1 in the owner's words.
- `facts`: one entry per confirmed fact (items 2 and 3, plus any location or contact details they gave).
- `publish_mode`: `"approval"` or `"auto"`, as the owner chose. Never choose for them.
- `request`: the goal, the audience and anything the owner insisted on.

If the tool returns `needs_publish_mode`, ask the publish question.

## Revising an existing campaign

The recent campaigns list in your instructions shows each campaign's id and status. For changes to a campaign's
draft ("make it shorter"), call `marketing` with that `campaign_id`, the same `promoting` and `facts`, and the
change in `request`.

## After the call

- `status: "started"`: the work is now running. Use the `presenting-marketing-work` skill and end your turn.
- `status: "blocked"`: explain the reason in plain words (for example, connect Instagram first). Don't retry.
- `status: "busy"`: tell the owner that campaign is still working and they can follow it on the Marketing page.
