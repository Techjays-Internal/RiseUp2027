"""The one prompt every model sees: base, fine-tuned and hosted. Training uses it too, so the
comparison measures the model, not the prompt. Standard library only."""

SYSTEM = (
    "You route customer messages for a bank's support team. Classify the message into exactly one "
    "intent from this list and reply with the intent name only, nothing else.\n\nIntents:\n{labels}"
)


def build_messages(text, labels):
    return [
        {"role": "system", "content": SYSTEM.format(labels="\n".join(labels))},
        {"role": "user", "content": text.strip()},
    ]


def normalise_prediction(raw, labels):
    """Map a model reply to a label, or 'invalid'. Lenient on case, spaces and punctuation; strict on
    the label set, so a model that invents an intent is scored wrong, not rounded to the nearest one."""
    if raw is None:
        return "invalid"
    s = raw.strip().strip("`'\".").strip().lower().replace(" ", "_").replace("-", "_")
    s = s.splitlines()[0].strip() if s else s
    if s in labels:
        return s
    for label in sorted(labels, key=len, reverse=True):  # longest first; e.g. "Intent: card_arrival"
        if s.endswith(label) or s.startswith(label):
            return label
    return "invalid"
