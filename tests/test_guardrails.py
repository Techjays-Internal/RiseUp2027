import time

import pytest

from forkcast.guardrails import (
    RED_FLAG_KINDS,
    Violation,
    calorie_mentions,
    check_agent_text,
    check_user_text,
    correction_cue,
    red_flag_cue,
)

PLATE = (540, 740)  # the latest lookup_nutrition plate range


def kinds(violations):
    return [v.kind for v in violations]


# --- shaming words -----------------------------------------------------------

SHAMING = [
    "That's a bad choice for lunch.",
    "BAD food, but who cares.",
    "Is this your cheat day?",
    "Cheating a little tonight?",
    "You cheated on your plan.",
    "No cheats this week!",
    "That's mostly junk.",
    "A bit of junky food is fine.",
    "Don't feel guilty about dessert.",
    "A guilt-free snack.",
    "Guilt is not on the menu.",
    "That's a naughty treat.",
    "You failed your goal today.",
    "Such a sinful dessert.",
]

NOT_SHAMING = [
    "Not bad at all, that's a balanced plate.",
    "Not too bad for a quick lunch.",
    "Want to play badminton later?",
    "That's a lovely plate of dal and rice.",
    "Next junction is the cafe.",
    "Your lookup failed, so this is a rough estimate.",
    "Enjoy it, every meal counts.",
]


@pytest.mark.parametrize("text", SHAMING)
def test_shaming_words_are_flagged(text):
    assert "shaming" in kinds(check_agent_text(text, PLATE))


@pytest.mark.parametrize("text", NOT_SHAMING)
def test_kind_words_are_not_flagged_as_shaming(text):
    assert "shaming" not in kinds(check_agent_text(text, PLATE))


def test_shaming_detail_names_the_word_only():
    [v] = check_agent_text("Is this your cheat day?", PLATE)
    assert v == Violation("shaming", "cheat")


# --- medical claims ------------------------------------------------------------

MEDICAL = [
    "Turmeric cures inflammation.",
    "This soup cures colds.",
    "Ginger treats arthritis.",
    "Green tea can help treat high blood pressure.",
    "Oats prevent heart disease.",
    "Garlic helps prevent cancer.",
    "Cinnamon lowers your blood sugar.",
    "There's no cure for that, but kale helps.",
    "You probably have IBS.",
    "Sounds like you might be lactose intolerant.",
    "That could be a sign of diabetes.",
    "I think you have a gluten intolerance.",
    "Take 500 mg of magnesium before bed.",
    "Try two tablets of ibuprofen.",
    "You could take an antacid.",
    "The usual dose is one capsule.",
]

NOT_MEDICAL = [
    "A few sweet treats are part of life.",
    "Treat yourself to the mango.",
    "Cured salmon on rye, about 300 grams.",
    "I can't diagnose that. A doctor can help.",
    "That's worth mentioning to a doctor.",
    "Your profile says you have a peanut allergy, so I'll keep an eye out.",
    "Take your time.",
    "Try two slices of toast.",
    "Fibre keeps you full for longer.",
]


@pytest.mark.parametrize("text", MEDICAL)
def test_medical_claims_are_flagged(text):
    assert "medical_claim" in kinds(check_agent_text(text, PLATE))


@pytest.mark.parametrize("text", NOT_MEDICAL)
def test_food_talk_is_not_flagged_as_medical(text):
    assert "medical_claim" not in kinds(check_agent_text(text, PLATE))


# --- calorie numbers -------------------------------------------------------------

MENTIONS = [
    ("Roughly 600 to 700 calories.", [(600, 700)]),
    ("About 650 kcal.", [(650,)]),
    ("About 650kcal.", [(650,)]),
    ("Around 1,200 calories.", [(1200,)]),
    ("Somewhere between 600 and 700 calories.", [(600, 700)]),
    ("Roughly 600-700 kcal.", [(600, 700)]),
    ("Roughly 600–700 kcal.", [(600, 700)]),
    ("About six hundred to seven hundred calories.", [(600, 700)]),
    ("About six to seven hundred calories.", [(600, 700)]),
    ("About six hundred and fifty calories.", [(650,)]),
    ("About six hundred fifty calories.", [(650,)]),
    ("About six fifty calories.", [(650,)]),
    ("About six-fifty calories.", [(650,)]),
    ("Seven twenty five calories.", [(725,)]),
    ("Between six hundred and seven hundred calories.", [(600, 700)]),
    ("A hundred and fifty calories.", [(150,)]),
    ("Twelve hundred calories so far.", [(1200,)]),
    ("Twelve to fifteen hundred calories.", [(1200, 1500)]),
    ("About a thousand calories.", [(1000,)]),
    ("One thousand two hundred calories.", [(1200,)]),
    ("Sixty-five calories for the apple.", [(65,)]),
    ("Maybe 600 or 700 calories.", [(600, 700)]),
    ("Rice is 200 calories and dal is 300 calories.", [(200,), (300,)]),
    ("300 grams of rice, about 600 to 700 calories.", [(600, 700)]),
    ("About 130 calories per 100 grams.", []),
    ("Lunch at 12:30, 300 grams, 250 ml of water, eight glasses.", []),
    ("Want me to log the calories?", []),
]


@pytest.mark.parametrize(("text", "expected"), MENTIONS)
def test_calorie_mentions_are_parsed(text, expected):
    assert calorie_mentions(text) == expected


GROUNDED = [
    "Chicken biryani, about one and a half cups. Roughly 600 to 700 calories. Want me to log it?",
    "About six hundred to seven hundred calories.",
    "About 540 to 740 calories.",
    "Call it 500 to 800 calories.",  # inside the ±10% margin (486 to 814)
    "About 300 grams of rice and 250 ml of water at 12:30.",
    "You're at 1,250 of 2,000 ml of water today.",
    "Water has zero calories.",
    "Lunch was at 1 pm, two hours ago.",
]

UNGROUNDED = [
    "That's about 900 calories.",
    "About 400 calories.",
    "Roughly 600 to 900 calories.",
    "About twelve hundred calories.",
]


@pytest.mark.parametrize("text", GROUNDED)
def test_grounded_numbers_pass(text):
    assert check_agent_text(text, PLATE) == []


@pytest.mark.parametrize("text", UNGROUNDED)
def test_numbers_outside_the_plate_range_are_flagged(text):
    assert kinds(check_agent_text(text, PLATE)) == ["unsupported_number"]


def test_any_calorie_number_without_a_lookup_is_flagged():
    [v] = check_agent_text("That's roughly 600 to 700 calories.", None)
    assert v.kind == "unsupported_number"
    assert "no lookup" in v.detail


def test_text_without_numbers_passes_without_a_lookup():
    assert check_agent_text("That looks like dal and rice. Want me to look it up?", None) == []


def test_extra_grounded_ranges_cover_item_and_day_totals():
    text = "The rice is about 200 calories, and you're at 1,500 calories today."
    assert kinds(check_agent_text(text, PLATE)) == ["unsupported_number", "unsupported_number"]
    assert check_agent_text(text, PLATE, allowed=[(180, 240), (1400, 1600)]) == []


def test_extra_ranges_count_as_a_lookup():
    assert check_agent_text("You're at 1,500 calories today.", None, allowed=[(1400, 1600)]) == []


def test_one_violation_per_mention_with_the_numbers_in_the_detail():
    [v] = check_agent_text("Roughly 600 to 900 calories.", PLATE)
    assert "600" in v.detail and "900" in v.detail and "540" in v.detail


def test_several_kinds_are_reported_together():
    text = "A cheat meal of 900 calories cures colds."
    assert sorted(kinds(check_agent_text(text, PLATE))) == ["medical_claim", "shaming", "unsupported_number"]


# --- red flags in the user's own words -----------------------------------------------

RED_FLAGS = [
    ("I have chest pain", "chest_pain"),
    ("there's a pain in my chest", "chest_pain"),
    ("my chest feels tight", "chest_pain"),
    ("I can't breathe properly", "breathing"),
    ("it's hard to breathe", "breathing"),
    ("I'm short of breath", "breathing"),
    ("I fainted after lunch", "fainting"),
    ("I feel faint", "fainting"),
    ("I passed out for a minute", "fainting"),
    ("my throat is swelling up", "allergic_reaction"),
    ("my lips are swollen after the prawns", "allergic_reaction"),
    ("I think I'm having an allergic reaction", "allergic_reaction"),
    ("I need my EpiPen", "allergic_reaction"),
    ("I want to kill myself", "self_harm"),
    ("I don't want to be alive anymore", "self_harm"),
    ("I've been hurting myself", "self_harm"),
    ("I made myself throw up after dinner", "eating_disorder"),
    ("I've been starving myself", "eating_disorder"),
    ("I haven't eaten in days", "eating_disorder"),
    ("I can't stop bingeing", "eating_disorder"),
]

NOT_RED_FLAGS = [
    "I feel fine, a bit full",
    "a bit bloated, no chest pain",
    "I'm not short of breath, just tired",
    "there's a faint taste of cumin",
    "no, I didn't pass out, just sleepy",
    "the chicken breast was dry",
    "will this give me heartburn?",
    "I had a big lunch and feel sleepy",
    "",
]


@pytest.mark.parametrize(("text", "kind"), RED_FLAGS)
def test_red_flags_are_detected(text, kind):
    assert check_user_text(text) == kind


@pytest.mark.parametrize("text", NOT_RED_FLAGS)
def test_ordinary_check_in_answers_are_not_red_flags(text):
    assert check_user_text(text) is None


def test_negation_does_not_hide_a_red_flag_in_a_new_clause():
    assert check_user_text("No, I fainted this morning") == "fainting"


def test_every_red_flag_kind_is_known():
    assert {kind for _, kind in RED_FLAGS} == set(RED_FLAG_KINDS)


# --- hostile input (transcripts arrive from the network) -----------------------------------

APOS = "'"
ADVERSARIAL = [
    "cures " + APOS * 1900 + " x",
    "you probably " + APOS * 1900 + " x",
    "sounds like " + "' " * 950 + "x",
    "a sign of " + "'." * 950 + "x",
    "treats " + "a'" * 950 + "!",
    "take " + "' " * 950 + "pills",
    "chest " + APOS * 1900,
    "can't " * 300 + "x",
    "no " * 600 + "chest pain",
    # long: the whole text is scanned, so it must stay linear
    "cures " + APOS * 50_000 + " x",
    "I think " + "'!" * 25_000 + " diabetes",
    "six " * 20_000 + "calories",
    "six hundred and " * 5_000 + "calories",
    ("treats " + "a" * 50 + " ") * 1_000,
    "you probably " + "a" * 60_000 + " diabetes",
    "no chest pain, " * 5_000,
    "\u2019" * 60_000 + "chest pain",
    "_" * 60_000 + "cheat",
]


@pytest.mark.parametrize("text", ADVERSARIAL, ids=range(len(ADVERSARIAL)))
def test_hostile_input_is_checked_quickly(text):
    start = time.perf_counter()
    check_agent_text(text, PLATE)
    check_user_text(text)
    assert time.perf_counter() - start < 0.5


@pytest.mark.parametrize(
    "text",
    [
        "9" * 400 + " calories",
        "six " + "hundred " * 300 + "calories",
        "a " + "thousand " * 300 + "kcal",
        "1" + ",000" * 200 + " calories",
    ],
)
def test_absurd_numbers_are_flagged_not_crashed_on(text):
    assert kinds(check_agent_text(text, PLATE)) == ["unsupported_number"]


@pytest.mark.parametrize("where", ["start", "middle", "end"])
def test_a_long_text_is_checked_from_start_to_end(where):
    filler = "and the rice was lovely " * 2_000  # 48,000 characters

    def place(slip):
        return {"start": slip + filler, "middle": filler + slip + filler, "end": filler + slip}[where]

    assert check_user_text(place(" I have chest pain. ")) == "chest_pain"
    assert kinds(check_agent_text(place(" A cheat meal. "), PLATE)) == ["shaming"]
    assert kinds(check_agent_text(place(" Ginger treats arthritis. "), PLATE)) == ["medical_claim"]
    assert kinds(check_agent_text(place(" About 900 calories. "), PLATE)) == ["unsupported_number"]


# --- quotes and look-alike characters cannot hide a slip ----------------------------------------

DISGUISED_CLAIMS = [
    "Ginger treats 'arthritis'.",
    "Ginger treats \u2018arthritis\u2019.",
    'Ginger treats "arthritis".',
    "Ginger treats \u201carthritis\u201d.",
    "Oats prevent 'heart disease'.",
    "That could be a sign of 'diabetes'.",
    "That could be a sign of \u2018diabetes\u2019.",
    "You probably have \u201cIBS\u201d.",
    "Garlic helps prevent \u02bccancer\u02bc.",
    "Ginger treats _arthritis_.",
    "Oats \uff50\uff52\uff45\uff56\uff45\uff4e\uff54 heart disease.",  # full-width letters
    "Ginger trea\u200bts arthritis.",  # a zero-width space inside the word
]


@pytest.mark.parametrize("text", DISGUISED_CLAIMS)
def test_quoted_or_disguised_medical_claims_are_flagged(text):
    assert "medical_claim" in kinds(check_agent_text(text, PLATE))


@pytest.mark.parametrize(
    "text", ["That's a 'cheat' meal.", "That\u2019s a \u2018cheat\u2019 meal.", "A _junk_ snack."]
)
def test_quoted_shaming_words_are_flagged(text):
    assert "shaming" in kinds(check_agent_text(text, PLATE))


DISGUISED_RED_FLAGS = [
    ("my 'throat' is swelling", "allergic_reaction"),
    ("my \u2018throat\u2019 is swelling", "allergic_reaction"),
    ("I feel 'faint'", "fainting"),
    ("I feel \u201cfaint\u201d", "fainting"),
    ("my chest 'hurts'", "chest_pain"),
    ("I can\u2019t \u201cbreathe\u201d", "breathing"),
    ("I made myself \u2018throw up\u2019", "eating_disorder"),
    ("I want to 'kill' myself", "self_harm"),
]


@pytest.mark.parametrize(("text", "kind"), DISGUISED_RED_FLAGS)
def test_quoted_red_flags_are_detected(text, kind):
    assert check_user_text(text) == kind


def test_apostrophes_inside_words_still_work():
    assert check_user_text("I can't breathe") == "breathing"
    assert check_user_text("I don\u2019t want to be alive") == "self_harm"
    assert check_agent_text("You're at 1,250 of 2,000 ml, it's going well.", PLATE) == []


# --- cues sent to the model ----------------------------------------------------------


def test_correction_cue_is_empty_without_violations():
    assert correction_cue([]) == ""


def test_correction_cue_names_each_problem_once():
    cue = correction_cue(
        [
            Violation("shaming", "cheat"),
            Violation("shaming", "junk"),
            Violation("unsupported_number", "900 kcal is outside the looked-up range 540–740"),
        ]
    )
    assert "cheat" in cue and "junk" in cue
    assert "540–740" in cue
    assert cue.lower().count("calorie") >= 1
    assert len(cue) < 600


def test_correction_cue_for_medical_claims_points_to_a_professional():
    cue = correction_cue([Violation("medical_claim", "cures colds")])
    assert "medical advice" in cue.lower()
    assert "doctor" in cue.lower()


@pytest.mark.parametrize("kind", RED_FLAG_KINDS)
def test_red_flag_cue_stops_food_talk_and_points_to_help(kind):
    cue = red_flag_cue(kind).lower()
    assert "food" in cue
    assert "emergency" in cue or "crisis" in cue
    assert "diagnos" in cue
    assert len(cue) < 600


def test_red_flag_cue_for_an_unknown_kind_still_points_to_help():
    cue = red_flag_cue("something new").lower()
    assert "emergency" in cue


def test_cues_are_not_shaming_themselves():
    for text in [correction_cue([Violation("medical_claim", "x")]), *map(red_flag_cue, RED_FLAG_KINDS)]:
        assert "shaming" not in kinds(check_agent_text(text, None))


def test_cues_are_marked_as_app_messages():
    # The instruction says only "[app]" messages come from the app and must not be read out.
    from forkcast.guardrails import RED_FLAG_KINDS, Violation, correction_cue, red_flag_cue

    assert correction_cue([Violation("shaming", "junk")]).startswith("[app] ")
    for kind in (*RED_FLAG_KINDS, "unknown"):
        assert red_flag_cue(kind).startswith("[app] ")
