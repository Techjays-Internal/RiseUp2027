"""python -m quickstart.cli [--chat] <question>"""

import sys

from quickstart.chat import pirate_chat, pirate_respond


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    use_chat = "--chat" in args
    question = " ".join(a for a in args if a != "--chat") or "How do I check if a Python object is an instance of a class?"
    print(pirate_chat(question) if use_chat else pirate_respond(question))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
