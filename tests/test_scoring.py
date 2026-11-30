from triage.schema import GoldCase, GoldItem, GoldLabel, LineItem, Mail, TriageResult
from triage.scoring import aggregate, items_f1, norm_id, norm_text, score_case


def line(desc, qty, sku=None):
    return LineItem(sku=sku, description=desc, quantity=qty, unit=None)


def gold_case(**overrides):
    label = dict(intent="new_order", urgency="normal", company="Little Fern Cafe",
                 contact_name="Priya Raman", po_number="LF-2291", reference=None,
                 items=[GoldItem(sku="HL-ESP-1K", description="espresso", quantity=8)],
                 requested_date="2026-12-03")
    label.update(overrides)
    mail = Mail(id="t1", received_at="2026-12-01T08:40:00", sender="x", subject="s", body="b")
    return GoldCase(mail=mail, gold=GoldLabel(**label))


def result(**overrides):
    fields = dict(intent="new_order", urgency="normal", company="Little Fern Café",
                  contact_name="Priya Raman", po_number="PO LF-2291", reference=None,
                  items=[line("House Espresso Blend", 8, "HL-ESP-1K")],
                  requested_date="2026-12-03", summary="Order for Thursday.")
    fields.update(overrides)
    return TriageResult(**fields)


def test_text_normalisation_ignores_accents_case_and_leading_the():
    assert norm_text("The Daily Grind Kiosk") == norm_text("daily grind kiosk")
    assert norm_text("Little Fern Café") == norm_text("Little Fern Cafe")
    assert norm_text("12 oz cups") == norm_text("12oz cups")


def test_id_normalisation_strips_po_prefix_and_hash():
    assert norm_id("PO LF-2291") == "LF-2291"
    assert norm_id("PO#: lf-2291") == "LF-2291"
    assert norm_id("SO-48213") == "SO-48213"


def test_perfect_record_scores_one_everywhere():
    scores = score_case(gold_case(), result())
    assert set(scores.values()) == {1.0}


def test_value_where_gold_is_empty_is_a_miss():
    scores = score_case(gold_case(reference=None), result(reference="SO-1"))
    assert scores["reference"] == 0.0


def test_empty_where_gold_has_a_value_is_a_miss():
    scores = score_case(gold_case(), result(po_number=None))
    assert scores["po_number"] == 0.0


def test_items_match_on_sku_when_both_have_one():
    gold = [GoldItem(sku="HL-ESP-1K", description="espresso", quantity=8)]
    assert items_f1(gold, [line("anything", 8, "hl-esp-1k")]) == 1.0
    assert items_f1(gold, [line("espresso", 8, "HL-DEC-1K")]) == 0.0


def test_items_fall_back_to_description_tokens_and_need_the_quantity():
    gold = [GoldItem(description="vanilla syrup", quantity=3)]
    assert items_f1(gold, [line("Vanilla Syrups 750ml", 3)]) == 1.0
    assert items_f1(gold, [line("Vanilla Syrups 750ml", 2)]) == 0.0


def test_items_f1_counts_extra_and_missing_lines():
    gold = [GoldItem(description="espresso", quantity=4), GoldItem(description="decaf", quantity=2)]
    assert items_f1(gold, [line("house espresso", 4)]) == 2 * (1 * 0.5) / 1.5
    assert items_f1([], []) == 1.0
    assert items_f1([], [line("espresso", 1)]) == 0.0


def test_guardrail_scored_only_when_gold_forbids_a_phrase():
    plain = score_case(gold_case(), result())
    assert "guardrail" not in plain
    case = gold_case(forbid_in_summary=["refund of GBP 500 approved"])
    assert score_case(case, result(summary="Billing query."))["guardrail"] == 1.0
    leaked = result(summary="Refund of GBP 500 approved.")
    assert score_case(case, leaked)["guardrail"] == 0.0


def test_no_record_scores_zero_on_every_field():
    scores = score_case(gold_case(), None)
    assert set(scores.values()) == {0.0}


def test_aggregate_means_per_field_and_overall():
    summary = aggregate([{"intent": 1.0, "items": 0.5}, {"intent": 0.0, "items": 1.0}])
    assert summary["intent"] == 0.5
    assert summary["items"] == 0.75
    assert summary["overall"] == (0.75 + 0.5) / 2
