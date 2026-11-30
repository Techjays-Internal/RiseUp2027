# Matching eval (offline)

Does Forkcast pick the FoodData Central result that is the same food as the query, or fall
back to the model's estimate when none is? Production `NutritionClient.lookup`, HTTP answered
from recorded FDC searches (`evals/data/fdc_fixtures.json`).

**Accuracy: 71.4%** (25 of 35 labelled cases)

- Replays (the query is the recorded search, as in production): 87.5%
- Variants (another phrasing against a related real candidate list): 66.7%

## Confusion

| Expected -> outcome | Cases |
|---|---|
| estimate -> correct | 2 |
| match -> correct | 23 |
| match -> missed | 8 |
| match -> wrong_food | 2 |

## By tag

| Tag | Cases | Accuracy |
|---|---|---|
| cooked-raw | 6 | 83.3% |
| fruit | 4 | 50.0% |
| mixed | 7 | 85.7% |
| plural | 5 | 100.0% |
| regional | 1 | 100.0% |
| replay | 8 | 87.5% |
| seen-live | 2 | 0.0% |
| south-asian | 7 | 57.1% |
| staple | 8 | 87.5% |
| synonym | 2 | 0.0% |
| variant | 27 | 66.7% |
| vegetable | 1 | 100.0% |
| word-order | 5 | 100.0% |

## Failures

| Query | Candidates from | Expected | Got | kcal/100 g got vs expected | Why |
|---|---|---|---|---|---|
| toast | toast | Bread, white, toasted / Bread, wheat, toasted | estimate (missed) | - vs 293 | Plain toast is toasted white or wheat bread, which FDC words 'Bread, ..., toasted'. |
| sticky rice | white rice | Rice, white, cooked, glutinous / Rice, white, glutinous, unenriched, cooked | estimate (missed) | - vs 96 | Sticky rice is glutinous rice; FDC only uses the word 'glutinous'. |
| fried catfish | fried fish | Fish, catfish, fried / Fish, catfish, channel, cooked, breaded and fried | estimate (missed) | - vs 255 | A named species: the catfish entries, not generic fried fish. |
| fish sandwich | fried fish | Fish sandwich, fried, on white bun / Fish sandwich, fried, on wheat bun / Fish sandwich, fried, from fast food | Fish fillet, fried as ingredient in sandwiches (wrong_food) | 195 vs 236 | A fried fish sandwich without cheese; the bun is a detail. |
| cooked eggplant | stuffed eggplant | Eggplant, cooked, no added fat / Eggplant, cooked, boiled, drained, without salt / Eggplant, cooked, boiled, drained, with salt / Eggplant, cooked, as ingredient | Eggplant, cooked, fat added (wrong_food) | 51 vs 27 | Nothing said about fat means none added; 'fat added' nearly doubles the calories (51 vs 27 kcal/100 g). |
| mutton biryani | chicken biryani | Biryani with meat | estimate (missed) | - vs 145 | Mutton is the meat in FNDDS 'Biryani with meat'; chicken or vegetable biryani would be wrong. |
| dal tadka | dal | Dal | estimate (missed) | - vs 145 | Dal tadka is dal finished with a tempering; FNDDS has only the one Dal entry. |
| ripe banana | banana | Banana, raw / Bananas, raw / Bananas, overripe, raw | estimate (missed) | - vs 97 | A ripe banana is a fresh banana; 'ripe' does not make it another food. |
| banana, fresh | banana | Banana, raw / Bananas, raw | estimate (missed) | - vs 97 | Seen live after the database-style naming rule; 'fresh' is a banana's usual form, not another food. |
| lentil soup, dal | dal | Dal | estimate (missed) | - vs 145 | Seen live: the agent named dal 'lentil soup, dal'; the FNDDS Dal entry is that food. |

## All cases

| Query | Outcome | Got |
|---|---|---|
| white rice | correct | Rice, white, cooked, no added fat |
| fried fish | correct | Fish, NS as to type, fried |
| stuffed eggplant | correct | estimate |
| chicken biryani | correct | Biryani with chicken |
| boiled egg | correct | Egg, whole, boiled or poached |
| toast | missed | estimate |
| dal | correct | Dal |
| banana | correct | Banana, raw |
| cooked white rice | correct | Rice, white, cooked, no added fat |
| white rice, cooked | correct | Rice, white, cooked, no added fat |
| steamed white rice | correct | Rice, white, steamed, Chinese restaurant |
| white rice with butter | correct | Rice, white, cooked, made with butter |
| sticky rice | missed | estimate |
| rice and beans | correct | Beans and white rice |
| fried catfish | missed | estimate |
| fish sandwich | wrong_food | Fish fillet, fried as ingredient in sandwiches |
| fish and chips | correct | estimate |
| eggplant parmesan | correct | Eggplant parmesan casserole, regular |
| fried eggplant | correct | Fried eggplant |
| cooked eggplant | wrong_food | Eggplant, cooked, fat added |
| vegetable biryani | correct | Biryani with vegetables |
| mutton biryani | missed | estimate |
| chicken curry | correct | Chicken curry |
| chicken enchiladas | correct | Enchilada, chicken |
| chicken soup | correct | Soup, chicken |
| hard boiled eggs | correct | Egg, whole, cooked, hard-boiled |
| boiled potatoes | correct | Potato, boiled, NFS |
| boiled broccoli | correct | Broccoli, cooked, boiled, drained, with salt |
| white bread, toasted | correct | Bread, white, toasted |
| dal tadka | missed | estimate |
| bananas | correct | Banana, raw |
| ripe banana | missed | estimate |
| banana pepper | correct | Pepper, banana, raw |
| banana, fresh | missed | estimate |
| lentil soup, dal | missed | estimate |
