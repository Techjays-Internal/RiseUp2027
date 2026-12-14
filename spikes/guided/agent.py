"""The guided loop: the model decides, arithmetic advises. A spike.

One run:

1. One model call reads the trigger and rates the five needs. The same
   call the app's utility agent makes.
2. The model gathers with three tools. `search_mail` and `get_thread` are
   the baseline's, and every message they show carries an estimate of its
   worth. `keep` is new: the model says what a message it read is good
   for, and gets the running totals and one line of advice back.
3. One model call writes the brief, asked for in the baseline's words.

Every decision is the model's: what to search, what to open, what to keep
and when to stop. The numbers come from `ledger.py`.

The split into a text-only tool loop and a separate typed writer is the
baseline's (`gathering/infrastructure/agents.py`): it is the one setup
that worked on the local model. Two things differ from the baseline. The
agent reports under its own name, and no tool result may fill the
context: a result is shortened to what still fits, and gathering ends
when almost nothing does.
"""

import json
import threading
import time
from collections.abc import Awaitable
from collections.abc import Callable
from typing import Annotated
from typing import Any

import ledger as ledgers
import pydantic
import pydantic_ai
from pydantic_ai import exceptions
from pydantic_ai import messages as pai_messages

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import utility_loop
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.domain import scoring
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import agents
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import utility_adapters

AGENT_NAME = "guided"
READER = "reader"
GATHERER = "gatherer"
WRITER = "writer"

# About how many characters of a tool result make one token. Measured on
# the first real run: three search results came to 2.7 to 2.9 characters
# per token by the model's own count. The low end, so the estimate errs
# towards "fuller". The model's count replaces it after every call.
CHARS_PER_TOKEN = 2.7
# The most messages one keep call may record.
KEEP_MAX = 4
# Room kept for the writer's instruction, on top of its output.
WRITE_INSTRUCTION_TOKENS = 350
# Below this much room, gathering ends and the brief is written.
MIN_ROOM_TOKENS = 300

# The second paragraph is the baseline's, word for word, so all three
# agents get the same rule for "nothing is needed".
SYSTEM = """\
You prepare an evidence brief for the owner of a mailbox ({owner}). You are \
given one new message, the trigger. Find what in the owner's EARLIER mail \
must be known to handle it, and nothing more.

Decide first whether anything is needed. A trigger that only acknowledges, \
thanks, approves or confirms receipt, and that asks nothing and states no \
new figure, date or commitment, needs nothing: call no tools and write \
EVIDENCE: none. Background on its topic is not a need. Search only when \
handling the trigger depends on a fact from earlier mail.

Tools. All of them only see mail sent before the trigger.
- search_mail finds earlier mail by keyword.
- get_thread reads one thread.
- keep records messages you have read and that must be known: which need \
they serve and how strongly. If you have only seen a snippet of a message, \
keep shows you its text first, and you call keep again if it must be known.

The numbers are advice. You decide.
- NEEDS lists the kinds of earlier fact that may matter (commitments, \
requests, state, tone, background), how much each matters and how much of \
it your kept messages cover. It starts as a guess from the trigger alone. \
Keeping a message corrects it.
- Every message a tool shows has an estimate: a rough guess, made before \
anyone read it, of what reading it is worth. Above zero means probably \
worth reading. A result marked "added by estimate" was brought up from \
deeper in the search because its estimate is high.
- An estimate can be wrong. Once you have read a message, your reading \
counts, not the estimate.
- ADVICE says whether more looking is likely to pay.

Rules:
- Gather only what is needed. If the trigger needs nothing from earlier \
mail, call no tools and say so.
- Try different keywords: people, companies, contract numbers, amounts.
- Call keep for every message that must be known, as soon as you have read \
it, even when its need was rated low or not needed.
- Cite only message ids (m-...) that a tool returned. Never invent an id.
- If the mail does not hold the answer, say so under GAPS. Do not guess.
- Stop when another search is unlikely to change the brief.

When done, reply with the brief only, in this layout:
SITUATION: one or two sentences.
EVIDENCE:
- m-xxxxxxxxxx: the fact, and why it matters.
(one line per item, or the word none)
GAPS: what is needed but was not found, or none."""


def _tokens(value: Any) -> float:
    return len(json.dumps(value)) / CHARS_PER_TOKEN


class _Recorder:
    """The steps and events of one run, and how full the context is."""

    def __init__(
        self,
        sink: gathering_service.EventSink | None,
        started: float,
        prompt_limit: float,
    ) -> None:
        self.steps: list[traces.TraceStep] = []
        self.returned: dict[str, None] = {}
        self.events: list[traces.RunEvent] = []
        # Tokens the gatherer's conversation holds so far, about.
        self.used = 0.0
        self.prompt_limit = prompt_limit
        # Tools run in worker threads, and two may finish at once.
        self.lock = threading.Lock()
        self._sink = sink
        self._started = started

    def room(self) -> float:
        """Tokens a tool result may still take."""
        return self.prompt_limit - self.used

    def emit(self, kind: traces.EventKind, **fields: Any) -> None:
        event = traces.RunEvent(
            seq=len(self.events),
            at_seconds=round(time.perf_counter() - self._started, 3),
            agent=AGENT_NAME,
            kind=kind,
            **fields,
        )
        self.events.append(event)
        if self._sink is not None:
            self._sink.emit(event)

    def starting(self, name: str) -> None:
        with self.lock:
            self.emit(traces.EventKind.STEP_STARTED, name=name)

    def done(self, step: traces.TraceStep) -> None:
        self.steps.append(step)
        self.emit(traces.EventKind.STEP, name=step.name, step=step)

    def model(
        self, name: str, latency: float, usage: Any, result: dict[str, Any]
    ) -> None:
        with self.lock:
            self.done(
                traces.TraceStep(
                    kind=traces.StepKind.MODEL,
                    name=name,
                    latency_seconds=round(latency, 3),
                    input_tokens=usage.input_tokens or 0,
                    output_tokens=usage.output_tokens or 0,
                    result=result,
                )
            )

    def tool(
        self,
        name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        started: float,
    ) -> None:
        """Records a tool call. The caller holds the lock."""
        for item in result.get("results", result.get("messages", [])):
            self.returned[item["id"]] = None
        self.used += _tokens(result)
        self.done(
            traces.TraceStep(
                kind=traces.StepKind.TOOL,
                name=name,
                latency_seconds=round(time.perf_counter() - started, 3),
                arguments=arguments,
                result=result,
            )
        )

    def sent_back(self, request: Any) -> None:
        """Records tool calls that were refused and returned to the model."""
        with self.lock:
            for part in request.parts:
                # A tool that refuses a call (ModelRetry) comes back as a
                # tool return marked "retried" in this library version.
                # The older retry part still carries output problems.
                text = ""
                if isinstance(part, pai_messages.RetryPromptPart):
                    text = part.model_response()
                elif (
                    isinstance(part, pai_messages.ToolReturnPart)
                    and part.outcome == "retried"
                ):
                    text = part.model_response_str()
                if text:
                    self.used += len(text) / CHARS_PER_TOKEN
                    self.done(
                        traces.TraceStep(
                            kind=traces.StepKind.TOOL,
                            name=part.tool_name or "output",
                            latency_seconds=0.0,
                            result={"error": text},
                            note="rejected and sent back to the model",
                        )
                    )

    def fit(
        self, result: dict[str, Any], key: str, *, drop_first: bool
    ) -> dict[str, Any]:
        """Shortens a result's list until it fits the room left.

        The caller holds the lock. Ollama cuts a prompt that is too long
        without saying so. A shorter result that says it was shortened is
        better than a silent cut.
        """
        items = list(result[key])
        fitted = {**result, key: items}
        left_out = 0
        while items and _tokens(fitted) > self.room():
            items.pop(0 if drop_first else -1)
            left_out += 1
        if left_out:
            fitted["left_out_to_fit"] = left_out
            fitted["note"] = "The context is nearly full. Write the brief."
        return fitted


def _reply(response: pai_messages.ModelResponse) -> dict[str, Any]:
    """A model reply as the trace keeps it: its text and its tool calls."""
    text: list[str] = []
    calls: list[dict[str, Any]] = []
    for part in response.parts:
        if isinstance(part, pai_messages.TextPart):
            text.append(part.content)
        elif isinstance(part, pai_messages.ToolCallPart):
            calls.append(
                {"tool": part.tool_name, "arguments": part.args_as_dict()}
            )
    return {
        "text": "\n".join(text),
        "tool_calls": calls,
        "finish_reason": str(response.finish_reason),
    }


# A search that starts from the trigger alone. Request in. Out, best
# first: each id with how strongly the message is tied to the trigger's
# matter, 0 to 1.
FirstLook = Callable[
    [gathering_service.RunRequest], Awaitable[list[tuple[str, float]]]
]
# How many of its results the opening message lists.
FIRST_LOOK_ROWS = 5
FIRST_LOOK = "first_look"
# Where the model meets the first look's results: listed in its first
# message, or added to the results of its own searches.
OPENING = "opening"
SEARCH = "search"


def _listed(
    hit: candidates.Hit, row: scoring.ScoreRow, added_by: str
) -> dict[str, Any]:
    """A message the arithmetic added, as a result row."""
    return {
        "id": hit.id,
        "thread_id": hit.thread_id,
        "date": hit.sent_at[:10],
        "from": hit.sender,
        "subject": hit.subject,
        "snippet": hit.view[: jsonl_mailbox.SNIPPET_CHARS],
        "estimate": ledgers.shown(row),
        "added_by": added_by,
    }


def opening(
    request: gathering_service.RunRequest,
    book: ledgers.Ledger,
    queries: dict[needs.NeedKind, list[str]],
    pointed: list[dict[str, Any]] | None = None,
) -> str:
    """The gatherer's first message: the trigger, then the first numbers."""
    lines = [
        agents.trigger_text(request),
        "",
        "NEEDS (a first guess, from the trigger alone):",
        *(f"- {line}" for line in book.lines()),
    ]
    suggested = [query for kind in needs.NeedKind for query in queries[kind]]
    if suggested:
        lines += [
            "",
            "SEARCHES THE FIRST READING SUGGESTED: " + "; ".join(suggested),
        ]
    if pointed:
        lines += [
            "",
            "EARLIER MAIL ON THE SAME MATTER (picked from the whole "
            "mailbox by the trigger itself, before any search; snippets "
            "only, not read yet; open a thread or call keep to read one; "
            "the estimate says whether reading it looks worth the cost):",
            *(json.dumps(row, ensure_ascii=False) for row in pointed),
        ]
    lines += ["", f"ADVICE: {book.advice().text}"]
    return "\n".join(lines)


class GuidedGatherer:
    """Gathers with tools and numbers, then writes a typed brief.

    Implements `gathering_service.GatheringAgent`.
    """

    def __init__(
        self,
        mailbox: jsonl_mailbox.JsonlMailbox,
        *,
        read_model: Any,
        gather_model: Any,
        write_model: Any,
        model_name: str,
        owner: str,
        context_tokens: int,
        config: scoring.ScoringConfig | None = None,
        numbers: ledgers.Numbers | None = None,
        events: gathering_service.EventSink | None = None,
        first_look: FirstLook | None = None,
        first_look_in: str = OPENING,
    ) -> None:
        """Initializes the agent.

        Args:
            mailbox: The mail the tools search.
            read_model: The model for the call that reads the trigger.
            gather_model: The model for the tool-using calls.
            write_model: The model for the call that writes the brief.
            model_name: The name reported in run facts.
            owner: The mailbox owner's address, for the prompts.
            context_tokens: How many tokens the model reads at most.
            config: The app's scoring numbers. Default: the frozen set.
            numbers: The guided loop's own numbers.
            events: Where each step is reported while a run goes on.
            first_look: A search that starts from the trigger alone.
            first_look_in: Where its best results go. `OPENING`: listed
                in the gatherer's first message. `SEARCH`: added, three
                at a time, to the results of the model's own searches.
        """
        if first_look_in not in (OPENING, SEARCH):
            raise ValueError(
                f"Unknown place for the first look: {first_look_in}"
            )
        self._mailbox = mailbox
        self._first_look = first_look
        self._first_look_in = first_look_in
        self._reader = utility_adapters.PydanticAIReader(
            read_model, owner=owner
        )
        self._gather_model = gather_model
        self._write_model = write_model
        self._model_name = model_name
        self._owner = owner
        self._config = config or scoring.ScoringConfig()
        self._numbers = numbers or ledgers.Numbers()
        self._events = events
        # What the gatherer's conversation may grow to: the writer must
        # still fit its instruction and its whole output after it.
        self._prompt_limit = float(
            context_tokens
            - agents.WRITE_OUTPUT_TOKENS
            - WRITE_INSTRUCTION_TOKENS
        )

    def digest(self) -> str:
        """The fingerprint of every number this agent uses."""
        return f"{self._config.digest()}+{self._numbers.digest()}"

    def _settings(self, max_tokens: int) -> Any:
        # The baseline's settings: fixed seed, no sampling, thinking off.
        return {
            "temperature": 0,
            "seed": 0,
            "max_tokens": max_tokens,
            "thinking": False,
        }

    def _context(
        self,
        request: gathering_service.RunRequest,
        queries: dict[needs.NeedKind, list[str]],
    ) -> candidates.LookupContext:
        message = request.trigger_message
        return candidates.LookupContext(
            as_of=request.as_of,
            owner=self._owner,
            trigger_id=message.id if message is not None else None,
            trigger_text=utility_loop.lookup_text(request),
            goal=request.goal,
            people=candidates.people(message, self._owner),
            need_queries=queries,
            figure_max_messages=self._config.figure_max_messages,
        )

    def _gatherer(
        self,
        request: gathering_service.RunRequest,
        recorder: _Recorder,
        book: ledgers.Ledger,
        queries: dict[needs.NeedKind, list[str]],
        waiting: list[tuple[candidates.Hit, float]],
    ) -> pydantic_ai.Agent[None, str]:
        """Builds the tool-using agent for one run.

        `waiting` holds the first look's results that a search is to add.
        """
        mailbox = self._mailbox
        numbers = self._numbers
        as_of = request.as_of
        base = self._context(request, queries)

        def search_mail(
            query: Annotated[str, pydantic.Field(min_length=1)],
            limit: Annotated[int, pydantic.Field(ge=1, le=8)] = 5,
        ) -> dict[str, Any]:
            """Keyword search over the mailbox owner's earlier mail.

            Returns the best matches: id, thread_id, date, sender, subject,
            a short snippet and an estimate of what reading it is worth.
            May add up to three messages from deeper in the search whose
            estimate is high.

            Args:
                query: Keywords, such as names, companies, contract numbers
                    or amounts.
                limit: How many results, 1 to 8.
            """
            started = time.perf_counter()
            recorder.starting("search_mail")
            # The baseline's results, unchanged.
            plain = mailbox.search(query, limit, as_of)
            # The same search, deeper, with the facts the estimate reads.
            # The model's own query counts as a query for every need.
            context = base.model_copy(
                update={
                    "need_queries": {
                        kind: [*queries[kind], query] for kind in needs.NeedKind
                    }
                }
            )
            found = mailbox.find_candidates(
                candidates.LookupRequest(
                    route=candidates.Route.TRIGGER,
                    query=query,
                    limit=numbers.pool,
                ),
                context,
            )
            hits = {hit.id: hit for hit in found.hits}
            with recorder.lock:
                copies = set(mailbox.duplicates(book.kept, list(hits)))
                results: list[dict[str, Any]] = []
                for item in plain["results"]:
                    hit = hits.get(item["id"])
                    if hit is None:
                        continue
                    row = book.offer(
                        hit, ledgers.KEYWORD, duplicate=hit.id in copies
                    )
                    results.append({**item, "estimate": ledgers.shown(row)})
                listed = {item["id"] for item in results}
                deeper = scoring.best_first(
                    [
                        book.estimate(hit, duplicate=hit.id in copies)
                        for hit in hits.values()
                        if hit.id not in listed and hit.id not in book.kept
                    ]
                )
                added: list[scoring.ScoreRow] = []
                for row in deeper[: numbers.picks]:
                    if row.score <= 0:
                        break
                    hit = hits[row.id]
                    book.offer(hit, ledgers.ESTIMATE)
                    added.append(row)
                    results.append(_listed(hit, row, ledgers.ESTIMATE))
                # Mail the first look tied to the trigger itself. The
                # model's own search words need not reach it.
                tied = [pair for pair in waiting if not book.knows(pair[0].id)]
                for hit, link in tied[: numbers.picks]:
                    row = book.offer(hit, ledgers.TRIGGER, link=link)
                    results.append(_listed(hit, row, ledgers.TRIGGER))
                result = recorder.fit(
                    {
                        "matches_in_mailbox": plain["matches_in_mailbox"],
                        "results": results,
                    },
                    "results",
                    drop_first=False,
                )
                recorder.tool(
                    "search_mail",
                    {"query": query, "limit": limit},
                    result,
                    started,
                )
                recorder.emit(
                    traces.EventKind.CANDIDATES_SCORED,
                    rows=added,
                    pool=len(hits),
                    detail=f"added by estimate: {len(added)}",
                )
            return result

        def get_thread(thread_id: str) -> dict[str, Any]:
            """Read the messages of one thread, oldest first.

            Args:
                thread_id: A thread_id that search_mail returned. Looks like
                    t-815342f855.
            """
            started = time.perf_counter()
            recorder.starting("get_thread")
            plain = mailbox.thread(thread_id, as_of)
            if "error" in plain:
                # The framework hands this text back to the model.
                raise pydantic_ai.ModelRetry(
                    f"{plain['error']}. {plain['hint']}"
                )
            found = mailbox.find_candidates(
                candidates.LookupRequest(
                    route=candidates.Route.THREAD,
                    thread_id=thread_id,
                    limit=jsonl_mailbox.THREAD_MESSAGES,
                ),
                base,
            )
            hits = {hit.id: hit for hit in found.hits}
            with recorder.lock:
                messages: list[dict[str, Any]] = []
                for item in plain["messages"]:
                    hit = hits.get(item["id"])
                    if hit is None:
                        messages.append(item)
                        continue
                    row = book.offer(hit, ledgers.THREAD)
                    messages.append({**item, "estimate": ledgers.shown(row)})
                # A long thread loses its oldest messages first.
                result = recorder.fit(
                    {**plain, "messages": messages},
                    "messages",
                    drop_first=True,
                )
                for item in result["messages"]:
                    if book.knows(item["id"]):
                        book.open(item["id"])
                recorder.tool(
                    "get_thread", {"thread_id": thread_id}, result, started
                )
            return result

        def keep(
            message_ids: Annotated[list[str], pydantic.Field(min_length=1)],
            need: needs.NeedKind,
            strength: ledgers.Strength,
        ) -> dict[str, Any]:
            """Record messages you have read that must be known.

            Returns the needs with how much of each is now covered, and
            advice on whether to keep looking. A message you have only
            seen a snippet of is not kept yet: its text is returned under
            `messages`, and you call keep again if it must be known.

            Args:
                message_ids: Ids of messages that serve the same need, at
                    most four. Each looks like m-80a445803f.
                need: The kind of fact they hold. commitments: a promise or
                    agreement. requests: an open request or a deadline.
                    state: a figure, date, term or decision. tone: the
                    history with a person. background: general background.
                strength: How strongly they settle that need.
            """
            started = time.perf_counter()
            recorder.starting("keep")
            # A longer list is cut, not refused: a refusal costs the model
            # one of its few steps.
            asked = list(dict.fromkeys(message_ids))
            message_ids = asked[:KEEP_MAX]
            with recorder.lock:
                unknown = [i for i in message_ids if not book.knows(i)]
                if unknown:
                    # The framework hands this text back to the model.
                    raise pydantic_ai.ModelRetry(
                        f"No tool returned {', '.join(unknown)}. Keep only "
                        "ids that search_mail or get_thread returned."
                    )
                unread = [i for i in message_ids if not book.opened(i)]
                again = [
                    message_id
                    for message_id in message_ids
                    if message_id not in unread
                    and not book.keep(message_id, need, strength)
                ]
                advice = book.advice()
                result: dict[str, Any] = {
                    "kept": book.kept,
                    "needs": book.lines(),
                    "advice": advice.text,
                }
                if again:
                    result["already_kept"] = again
                if len(asked) > KEEP_MAX:
                    result["left_out"] = (
                        f"One keep call takes at most {KEEP_MAX} messages. "
                        f"Not handled: {', '.join(asked[KEEP_MAX:])}."
                    )
                if unread:
                    # A judgment counts once the message was read. So the
                    # text is shown now, and the model decides again.
                    result["note"] = (
                        "Not kept yet: you had only seen a snippet of "
                        f"{', '.join(unread)}. The text is under messages. "
                        "Call keep again for those that must be known."
                    )
                    result["messages"] = [
                        book.text_of(message_id) for message_id in unread
                    ]
                    result = recorder.fit(result, "messages", drop_first=False)
                    for item in result["messages"]:
                        book.open(item["id"])
                recorder.tool(
                    "keep",
                    {
                        "message_ids": asked,
                        "need": need.value,
                        "strength": strength,
                    },
                    result,
                    started,
                )
                recorder.emit(
                    traces.EventKind.ITEM_TAKEN,
                    states=book.states,
                    detail=(
                        f"{', '.join(message_ids)} for {need.value}, "
                        f"{strength}. Read first: {len(unread)}. "
                        f"Advice: {'stop' if advice.stop else 'look'}."
                    ),
                )
            return result

        return pydantic_ai.Agent(
            self._gather_model,
            output_type=str,
            system_prompt=SYSTEM.format(owner=self._owner),
            tools=[search_mail, get_thread, keep],
            model_settings=self._settings(agents.GATHER_OUTPUT_TOKENS),
            retries=2,
        )

    def _writer(self) -> pydantic_ai.Agent[None, briefs.Brief]:
        """Builds the brief writer: no tools, output held to the schema."""
        return pydantic_ai.Agent(
            self._write_model,
            output_type=pydantic_ai.NativeOutput(briefs.Brief),
            model_settings=self._settings(agents.WRITE_OUTPUT_TOKENS),
            retries=2,
        )

    async def _looked(
        self, request: gathering_service.RunRequest
    ) -> list[tuple[candidates.Hit, float]]:
        """The first look's best results, each with its tie to the trigger.

        Raises:
            ValueError: A result was not sent before the trigger.
        """
        if self._first_look is None:
            return []
        people = candidates.people(request.trigger_message, self._owner)
        found: list[tuple[candidates.Hit, float]] = []
        for message_id, link in await self._first_look(request):
            if len(found) == FIRST_LOOK_ROWS:
                break
            message = self._mailbox.find(message_id)
            if message is None:
                continue
            if request.as_of is not None and message.sent_at >= request.as_of:
                raise ValueError(
                    f"The first look returned {message_id}, which was not "
                    "sent before the trigger."
                )
            hit = candidates.describe(
                message, owner=self._owner, people=people, share={}
            )
            found.append((hit, link))
        return found

    def _pointed(
        self,
        recorder: _Recorder,
        book: ledgers.Ledger,
        found: list[tuple[candidates.Hit, float]],
    ) -> list[dict[str, Any]]:
        """The first look's results as rows for the first message.

        They add to what the model can find. They hide nothing. Each row
        is recorded as shown, so the brief may cite it, and as an offer,
        so its estimate can be compared with a later judgment.
        """
        started = time.perf_counter()
        rows = [
            _listed(
                hit,
                book.offer(hit, ledgers.TRIGGER, link=link),
                ledgers.TRIGGER,
            )
            for hit, link in found
        ]
        if rows:
            # Nothing listed is nothing looked up: no step then.
            with recorder.lock:
                recorder.tool(FIRST_LOOK, {}, {"results": rows}, started)
        return rows

    async def gather(
        self, request: gathering_service.RunRequest
    ) -> gathering_service.RunOutcome:
        """Runs one trigger inside the request's limits.

        Never raises for a run that ends early: a model failure, the
        request limit or the time limit all give a brief that says so.
        """
        limit = request.time_limit_seconds
        started = time.perf_counter()
        recorder = _Recorder(self._events, started, self._prompt_limit)
        brief: briefs.Brief | None = None
        stop = briefs.StopReason.ERROR
        detail = ""
        book: ledgers.Ledger | None = None
        try:
            recorder.starting(READER)
            read = await self._reader.read(request)
            with recorder.lock:
                recorder.done(read.step)
            reading = read.reading or needs.fallback()
            queries = scoring.clean_queries(
                reading,
                utility_loop.lookup_text(request),
                request.goal,
                self._config,
            )
            book = ledgers.Ledger(
                scoring.start(reading, queries, self._config),
                self._config,
                self._numbers,
            )
            recorder.emit(
                traces.EventKind.READING_FINISHED,
                states=book.states,
                detail=(
                    reading.situation
                    if read.reading is not None
                    else f"fallback, every need assumed: {read.detail}"
                ),
            )
            found = await self._looked(request)
            in_opening = self._first_look_in == OPENING
            pointed = self._pointed(recorder, book, found) if in_opening else []
            history, stop, detail = await self._gather(
                request,
                recorder,
                started,
                book,
                queries,
                pointed,
                [] if in_opening else found,
            )
            sent = time.perf_counter()
            recorder.starting(WRITER)
            written = await self._writer().run(
                agents.write_instruction(stop),
                message_history=history,
                usage_limits=pydantic_ai.UsageLimits(
                    request_limit=1 + agents.RETRY_HEADROOM
                ),
                timeout=max(limit - (sent - started), 1.0),
            )
            recorder.model(
                WRITER,
                time.perf_counter() - sent,
                written.usage,
                {"text": written.output.model_dump_json(), "tool_calls": []},
            )
            brief = written.output
        except TimeoutError as problem:
            stop = briefs.StopReason.TIME_LIMIT
            detail = f"{type(problem).__name__}: {problem}"
        except exceptions.AgentRunError as problem:
            stop = briefs.StopReason.ERROR
            detail = f"{type(problem).__name__}: {problem}"
        if book is not None:
            # What every offered message was estimated at, and what the
            # model then did with it: the run's own record of how good
            # the numbers were.
            recorder.emit(
                traces.EventKind.GATHERING_STOPPED,
                states=book.states,
                detail=json.dumps(
                    {
                        "advice_at_stop": book.advice().model_dump(),
                        "offers": [o.model_dump() for o in book.report()],
                    }
                ),
            )
        if brief is None:
            brief = briefs.Brief(
                situation=(
                    f"The run stopped before a brief was written "
                    f"({stop.value}). {detail}"
                ),
                evidence=[],
                conflicts=[],
                gaps=["No brief was written, so nothing here was checked."],
                uncertain=[],
            )
        return gathering_service.RunOutcome(
            brief=brief,
            stop_reason=stop,
            stop_detail=detail,
            model=self._model_name,
            steps=recorder.steps,
            returned_ids=list(recorder.returned),
            seconds=round(time.perf_counter() - started, 3),
            events=recorder.events,
            agent=AGENT_NAME,
            scoring=self.digest(),
        )

    async def _gather(
        self,
        request: gathering_service.RunRequest,
        recorder: _Recorder,
        started: float,
        book: ledgers.Ledger,
        queries: dict[needs.NeedKind, list[str]],
        pointed: list[dict[str, Any]],
        waiting: list[tuple[candidates.Hit, float]],
    ) -> tuple[list[Any], briefs.StopReason, str]:
        """Steps the gatherer. Returns its messages and why it stopped.

        The stopping rules are here, and they are limits, not decisions.
        A node arrives before it runs. Before the model request that would
        pass a limit, we leave and give that call to the writer. The
        reader and the writer each take one of the run's steps.
        """
        limit = request.time_limit_seconds
        agent = self._gatherer(request, recorder, book, queries, waiting)
        first = opening(request, book, queries, pointed)
        recorder.used = (
            len(SYSTEM.format(owner=self._owner)) + len(first)
        ) / CHARS_PER_TOKEN
        most_calls = max(request.max_steps - 2, 0)
        model_calls = 0
        async with agent.iter(
            first,
            usage_limits=pydantic_ai.UsageLimits(
                request_limit=request.max_steps + agents.RETRY_HEADROOM
            ),
            timeout=limit,
        ) as agent_run:
            mark = time.perf_counter()
            async for node in agent_run:
                now = time.perf_counter()
                if pydantic_ai.Agent.is_model_request_node(node):
                    recorder.sent_back(node.request)
                    forced: briefs.StopReason | None = None
                    why = ""
                    if model_calls >= most_calls:
                        forced = briefs.StopReason.MAX_STEPS
                    elif now - started > agents.GATHER_TIME_SHARE * limit:
                        forced = briefs.StopReason.TIME_LIMIT
                    elif model_calls and recorder.room() < MIN_ROOM_TOKENS:
                        forced = briefs.StopReason.BUDGET
                        why = "the model's context is nearly full"
                    if forced is not None:
                        history: list[Any] = list(agent_run.all_messages())
                        if not any(m is node.request for m in history):
                            history.append(node.request)
                        return history, forced, why
                    model_calls += 1
                    recorder.starting(GATHERER)
                elif pydantic_ai.Agent.is_call_tools_node(node):
                    response = node.model_response
                    usage = response.usage
                    recorder.model(
                        GATHERER, now - mark, usage, _reply(response)
                    )
                    counted = (usage.input_tokens or 0) + (
                        usage.output_tokens or 0
                    )
                    if counted:
                        # The model's own count replaces the estimate.
                        recorder.used = float(counted)
                mark = now
            return (
                list(agent_run.all_messages()),
                briefs.StopReason.FINISHED,
                "",
            )
