"""Schema validation for constraint arguments, checked before the solver runs.

Why this file exists, concretely. On 2026-12-08 three faults were injected by
hand into validate_constraints on S003, a scenario whose ground truth is
infeasible:

    min_occupancy -> min_occupancey     {"feasible": true}
    value: 4.2 (a 420% floor)           accepted, verdict returned
    "value" deleted                     KeyError: 'value' out of the tool

The first is the one that matters. solver.py dispatches constraint types with
if/elif and no else, so a type it does not recognise is not an error - it is
nothing. The rule leaves the model, never reaches the problem, and the tool
reports the remaining set satisfiable. That is Monday's silent_relaxation bug
reachable by a single mistyped letter, and no trace line records it, because
from the harness's point of view nothing went wrong.

So the vocabulary here is CLOSED. An unrecognised type is a rejection, not a
skip. Everything else follows from the same rule: a constraint that cannot be
applied as written must be refused loudly rather than applied partially.

The messages are written for the model, not for a log reader. Each one names
the constraint by index, says what is wrong, and says what to send instead -
because the model's next move is to repair the argument and call again, and it
can only do that from the error text it gets back.
"""
import difflib

# The vocabulary, declared once. solver.py implements exactly these four.
SCHEMA = {
    "no_discount":      {"required": set(),     "optional": {"segment", "room_type", "dates"}},
    "max_discount":     {"required": {"value"}, "optional": {"segment", "room_type", "dates"}},
    "min_occupancy":    {"required": {"value"}, "optional": {"dates"}},
    "budget_share_cap": {"required": {"value"}, "optional": set()},
}

FRACTION_FIELDS = {"max_discount", "min_occupancy", "budget_share_cap"}


def _near(word, options):
    """'did you mean' for a typo. The repair hint is the whole point of the
    message: without it the model can only guess which letter it dropped."""
    hit = difflib.get_close_matches(str(word), sorted(options), n=1, cutoff=0.6)
    return f" Did you mean {hit[0]!r}?" if hit else ""


def _check_one(i, c, sc):
    """Problems with constraint i, as sentences the model can act on."""
    where = f"constraint[{i}]"
    if not isinstance(c, dict):
        return [f"{where} is {type(c).__name__}, not an object. "
                f"Each constraint must be a JSON object with a 'type' field."]

    t = c.get("type")
    if t is None:
        return [f"{where} has no 'type'. One of: {sorted(SCHEMA)}."]
    if t not in SCHEMA:
        # The headline failure. Never let this through as a no-op.
        return [f"{where} has unknown type {t!r}.{_near(t, SCHEMA)} "
                f"Known types: {sorted(SCHEMA)}. An unknown type is rejected, "
                f"not ignored - sending it would silently drop the rule."]

    spec = SCHEMA[t]
    allowed = spec["required"] | spec["optional"] | {"type"}
    problems = []

    for field in sorted(spec["required"] - set(c)):
        problems.append(f"{where} ({t}) is missing required field {field!r}.")

    for field in sorted(set(c) - allowed):
        problems.append(f"{where} ({t}) has unexpected field {field!r}."
                        f"{_near(field, allowed)} Allowed: {sorted(allowed)}. "
                        f"An unexpected field is rejected because a misspelt "
                        f"scope field would silently widen the rule.")

    if "value" in c and t in FRACTION_FIELDS:
        v = c["value"]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            problems.append(f"{where} ({t}) has value {v!r}, which is not a number. "
                            f"Send a fraction between 0 and 1.")
        elif not 0 <= v <= 1:
            # The percent/fraction slip deserves its own sentence: 85 and 0.85
            # are both plausible readings of "85% occupancy" and only one works.
            hint = (f" This looks like a percentage - send {v / 100:g} for {v:g}%."
                    if 1 < v <= 100 else "")
            problems.append(f"{where} ({t}) has value {v:g}, outside 0..1. "
                            f"Values are fractions, not percentages.{hint}")

    problems += _check_scope(where, t, c, sc)
    return problems


def _check_scope(where, t, c, sc):
    """Scope fields must name things the scenario actually has.

    A date, segment or room type that does not exist does not narrow a rule,
    it empties it - the constraint matches no cell and binds nothing. Same
    silent relaxation as the unknown type, by a different route.
    """
    problems = []
    for field, valid in (("segment", sc["segments"]), ("room_type", sc["room_types"])):
        if field in c and c[field] not in valid:
            problems.append(f"{where} ({t}) has {field}={c[field]!r}, which this "
                            f"scenario does not have.{_near(c[field], valid)} "
                            f"Available: {sorted(valid)}.")

    if "dates" in c:
        dates = c["dates"]
        if not isinstance(dates, list) or not dates:
            problems.append(f"{where} ({t}) has dates={dates!r}. Send a non-empty "
                            f"JSON array of date strings, or omit the field to "
                            f"apply the rule to every date.")
        else:
            unknown = [d for d in dates if d not in sc["dates"]]
            if unknown:
                problems.append(
                    f"{where} ({t}) names {len(unknown)} date(s) outside the "
                    f"scenario: {unknown[:4]}. The scenario runs "
                    f"{sc['dates'][0]}..{sc['dates'][-1]}. A date that is not in "
                    f"the scenario matches no rooms, so the rule would bind "
                    f"nothing.")
    return problems


def validate(constraints, sc):
    """-> list of problems, empty when the set is safe to send to the solver."""
    problems = []
    for i, c in enumerate(constraints):
        problems += _check_one(i, c, sc)
    return problems
