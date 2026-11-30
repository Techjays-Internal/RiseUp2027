"""Unit tests that need no model: the SMS parser, the tools, the totals, and the loop
driven by a scripted fake model.

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals.run_evals import has_number  # noqa: E402
from finance_agent import db, raw_agent  # noqa: E402
from finance_agent.sms import parse_bank_sms  # noqa: E402
from finance_agent.tools import ToolContext, amounts_in_text, execute_tool  # noqa: E402

TODAY = date(2026, 12, 4)
SETTINGS = SimpleNamespace(model="fake", max_steps=4)


def make_ctx(seed=False):
    conn = db.connect(":memory:")
    if seed:
        db.seed(conn, ROOT / "data" / "seed_transactions.json")
    return ToolContext(conn=conn, today=TODAY)


class SmsParserTests(unittest.TestCase):
    def test_upi_debit(self):
        r = parse_bank_sms("Rs.450.00 debited from A/c XX1234 on 04-12-26 to SWIGGY. UPI Ref 412345678901. -Demo Bank")
        self.assertEqual((r["type"], r["amount"], r["merchant"], r["date"], r["account_tail"]),
                         ("expense", 450.0, "SWIGGY", "2026-12-04", "1234"))

    def test_card_spend_with_commas_and_iso_date(self):
        r = parse_bank_sms("INR 1,250.00 spent on Demo Bank Card XX4321 at AMAZON on 2026-12-04. Avl Lmt INR 48,750.00")
        self.assertEqual((r["type"], r["amount"], r["merchant"], r["date"]),
                         ("expense", 1250.0, "AMAZON", "2026-12-04"))

    def test_salary_credit_ignores_available_balance(self):
        r = parse_bank_sms("Your A/c XX9876 is credited with Rs 55,000.00 on 01-Dec-26 by NEFT from ACME DEMO CORP. "
                           "Avl Bal Rs 61,200.50")
        self.assertEqual((r["type"], r["amount"], r["merchant"], r["date"]),
                         ("income", 55000.0, "ACME DEMO CORP", "2026-12-01"))

    def test_debited_and_credited_to_merchant_is_an_expense(self):
        r = parse_bank_sms("Rs.799.00 debited from A/c XX1234 on 03-12-26 and credited to MYNTRA. UPI Ref 612345678903")
        self.assertEqual((r["type"], r["amount"], r["merchant"]), ("expense", 799.0, "MYNTRA"))

    def test_upi_sent_and_received(self):
        sent = parse_bank_sms("Sent Rs.120.00 from Demo Bank AC X1234 to uber@demoupi on 03-12-26. UPI Ref 512345678902")
        self.assertEqual((sent["type"], sent["amount"], sent["merchant"]), ("expense", 120.0, "uber@demoupi"))
        got = parse_bank_sms("Rs 1,200.00 received in A/c XX9876 from RAVI K on 03-12-26. UPI Ref 712345678904")
        self.assertEqual((got["type"], got["amount"], got["merchant"]), ("income", 1200.0, "RAVI K"))

    def test_atm_withdrawal_slash_date(self):
        r = parse_bank_sms("Rs 2,000 withdrawn from A/c XX1234 at ATM MG ROAD on 02/12/2026. Avl Bal Rs 12,340.00")
        self.assertEqual((r["type"], r["amount"], r["date"]), ("expense", 2000.0, "2026-12-02"))

    def test_otp_is_rejected(self):
        r = parse_bank_sms("482913 is your OTP for a transaction of Rs 2,000.00 at FLIPKART. Do not share it.")
        self.assertFalse(r["ok"])
        self.assertIn("OTP", r["error"])

    def test_non_transaction_message_is_rejected(self):
        self.assertFalse(parse_bank_sms("Dear customer, your statement for November is ready.")["ok"])
        self.assertFalse(parse_bank_sms("")["ok"])

    def test_every_line_of_the_synthetic_file_parses_or_is_rejected_cleanly(self):
        lines = [l for l in (ROOT / "data" / "synthetic_sms.txt").read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.startswith("#")]
        results = [parse_bank_sms(l) for l in lines]
        self.assertEqual(sum(r["ok"] for r in results), 8)
        self.assertEqual(sum(not r["ok"] for r in results), 2)


class ToolTests(unittest.TestCase):
    def test_amounts_in_text(self):
        self.assertIn(200.0, amounts_in_text("spent 200 on lunch"))
        self.assertIn(2000.0, amounts_in_text("spent 2k on shoes"))
        self.assertIn(150000.0, amounts_in_text("bonus of 1.5 lakh"))
        self.assertIn(1250.0, amounts_in_text("paid 1,250.00 at the shop"))

    def test_add_transaction_happy_path(self):
        ctx = make_ctx()
        ctx.ground("spent 200 on lunch")
        _, r = execute_tool(ctx, "add_transaction", json.dumps({"amount": 200, "type": "expense", "category": "food"}))
        self.assertTrue(r["ok"])
        rows = db.all_transactions(ctx.conn)
        self.assertEqual((rows[0]["amount"], rows[0]["date"], rows[0]["source"]), (200.0, "2026-12-04", "chat"))

    def test_amount_the_user_never_typed_is_refused(self):
        ctx = make_ctx()
        ctx.ground("I bought some groceries")
        _, r = execute_tool(ctx, "add_transaction", {"amount": 500, "type": "expense", "category": "groceries"})
        self.assertFalse(r["ok"])
        self.assertIn("Do not guess", r["error"])
        self.assertEqual(db.all_transactions(ctx.conn), [])

    def test_bad_arguments_return_errors_not_exceptions(self):
        ctx = make_ctx()
        ctx.ground("200")
        bad = [
            ("add_transaction", "{not json"),
            ("add_transaction", {"amount": "200", "type": "expense", "category": "food"}),
            ("add_transaction", {"amount": -5, "type": "expense", "category": "food"}),
            ("add_transaction", {"amount": 200, "type": "spend", "category": "food"}),
            ("add_transaction", {"amount": 200, "type": "expense", "category": "petrol"}),
            ("add_transaction", {"amount": 200, "type": "expense", "category": "food", "date": "tomorrow"}),
            ("add_transaction", {"amount": 200, "type": "expense", "category": "food", "date": "2026-12-25"}),
            ("add_transaction", {"amount": 200, "type": "expense"}),
            ("add_transaction", {"amount": 200, "type": "expense", "category": "food", "id": 7}),
            ("get_summary", {"start_date": "2026-12-05", "end_date": "2026-12-01"}),
            ("delete_everything", {}),
        ]
        for name, args in bad:
            _, r = execute_tool(ctx, name, args)
            self.assertFalse(r["ok"], (name, args))
            self.assertTrue(r["error"])
        self.assertEqual(db.all_transactions(ctx.conn), [])

    def test_sms_amount_is_grounded_and_marked_as_sms(self):
        ctx = make_ctx()
        _, parsed = execute_tool(ctx, "parse_bank_sms", {"text": "Rs.450.00 debited from A/c XX1234 to SWIGGY."})
        self.assertTrue(parsed["ok"])
        _, r = execute_tool(ctx, "add_transaction", {"amount": 450, "type": "expense", "category": "food"})
        self.assertTrue(r["ok"])
        self.assertEqual(db.all_transactions(ctx.conn)[0]["source"], "sms")

    def test_seed_totals_match_the_golden_set(self):
        ctx = make_ctx(seed=True)
        self.assertEqual(len(db.all_transactions(ctx.conn)), 21)
        _, nov = execute_tool(ctx, "get_summary", {"start_date": "2026-11-01", "end_date": "2026-11-30"})
        self.assertEqual(nov["expense_by_category"]["food"], 1070.0)
        self.assertEqual(nov["total_expense"], 7689.0)
        self.assertEqual(next(iter(nov["expense_by_category"])), "shopping")
        _, day = execute_tool(ctx, "get_summary", {"start_date": "2026-12-02", "end_date": "2026-12-02"})
        self.assertEqual(day["total_expense"], 2010.0)
        _, dec = execute_tool(ctx, "get_summary", {"start_date": "2026-12-01", "end_date": "2026-12-04"})
        self.assertEqual((dec["total_income"], dec["total_expense"], dec["net"]), (56200.0, 18868.0, 37332.0))
        self.assertEqual(dec["expense_by_category"]["transport"], 220.0)

    def test_paise_are_exact(self):
        ctx = make_ctx()
        for _ in range(10):
            db.insert_transaction(ctx.conn, date="2026-12-04", type="expense", amount=0.1, category="other")
        self.assertEqual(db.summarize(ctx.conn, "2026-12-04", "2026-12-04")["total_expense"], 1.0)


def scripted_llm(replies):
    """A fake model that returns the given assistant messages in order."""
    replies = list(replies)
    calls = []

    def llm(settings, messages, tools):
        calls.append([dict(m) for m in messages])
        return replies.pop(0), {"prompt_tokens": 10, "completion_tokens": 5}, 1

    llm.calls = calls
    return llm


def tool_call(name, args, call_id="call_1"):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": call_id, "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)}}]}


class RawLoopTests(unittest.TestCase):
    def test_tool_call_then_answer(self):
        ctx = make_ctx()
        llm = scripted_llm([
            tool_call("add_transaction", {"amount": 200, "type": "expense", "category": "food"}),
            {"role": "assistant", "content": "Recorded Rs 200 under food."},
        ])
        result = raw_agent.run("spent 200 on lunch", ctx, SETTINGS, llm=llm, echo=False)
        self.assertEqual(result.stopped, "done")
        self.assertEqual(result.answer, "Recorded Rs 200 under food.")
        self.assertEqual(len(db.all_transactions(ctx.conn)), 1)
        self.assertEqual(result.trace.tools_called(), ["add_transaction"])
        # The second model call must see the tool result.
        self.assertEqual(llm.calls[1][-1]["role"], "tool")
        self.assertEqual(llm.calls[1][-1]["tool_call_id"], "call_1")
        totals = result.trace.totals()
        self.assertEqual((totals["model_calls"], totals["tool_calls"], totals["input_tokens"]), (2, 1, 20))

    def test_step_limit_stops_a_looping_model(self):
        ctx = make_ctx()
        looping = [tool_call("get_summary", {"start_date": "2026-12-01", "end_date": "2026-12-04"})] * 10
        result = raw_agent.run("how much did I spend?", ctx, SETTINGS, llm=scripted_llm(looping), echo=False)
        self.assertEqual(result.stopped, "max_steps")
        self.assertEqual(result.trace.totals()["model_calls"], SETTINGS.max_steps)

    def test_model_failure_is_reported_not_raised(self):
        from finance_agent.llm import LLMError

        def broken(settings, messages, tools):
            raise LLMError("HTTP 429 from the model endpoint.")

        result = raw_agent.run("spent 200 on lunch", make_ctx(), SETTINGS, llm=broken, echo=False)
        self.assertEqual(result.stopped, "error")
        self.assertIn("429", result.answer)

    def test_trace_is_saved_as_json(self):
        import tempfile
        llm = scripted_llm([{"role": "assistant", "content": "Hello."}])
        result = raw_agent.run("hi", make_ctx(), SETTINGS, llm=llm, echo=False)
        with tempfile.TemporaryDirectory() as tmp:
            saved = json.loads(result.trace.save(tmp).read_text(encoding="utf-8"))
        self.assertEqual(saved["answer"], "Hello.")
        self.assertEqual(saved["steps"][0]["kind"], "model")


class EvalCheckTests(unittest.TestCase):
    def test_has_number(self):
        self.assertTrue(has_number("You spent Rs 1,070 on food.", 1070))
        self.assertTrue(has_number("Total: ₹2010.00", 2010))
        self.assertFalse(has_number("You spent Rs 10,700.", 1070))
        self.assertFalse(has_number("You spent Rs 1,070.50.", 1070))


if __name__ == "__main__":
    unittest.main()
