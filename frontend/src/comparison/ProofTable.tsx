import type { Proof, ProofRow } from "../api/types.gen";
import { type AgentName, day, person } from "./derive";

type Props = {
  proof: Proof;
  onOpen: (messageId: string) => void;
};

type Verdict = "found" | "missed" | "unknown";

// Would ordinary search have found the mail the agents used? One row per
// mail: its place in two searches, and what each agent did with it.
export function ProofTable({ proof, onOpen }: Props) {
  const top = proof.top ?? 10;
  const measured = proof.semantic_model !== null;

  return (
    <section className="proof" aria-labelledby="proof-title">
      <h2 id="proof-title">Would ordinary search have found the same mail?</h2>
      <p className="proof-intro">
        The usual way to find earlier mail is to search and read the first {top}{" "}
        results. This table takes every mail an agent used, and the mail the
        answer key says matters, and shows the place each one gets in such a
        search. Keyword search matches words. Meaning search matches mail that
        says a similar thing in other words.
      </p>
      <p className="lede">{headline(proof, top)}</p>
      {!measured && (
        <p className="note">
          Meaning search was not measured, because no index was built. Run{" "}
          <code>make index</code>, then restart the worker.
        </p>
      )}
      <div className="proof-scroll">
        <table className="proof-table">
          <thead className="proof-head">
            <tr>
              <th scope="col">Mail</th>
              <th scope="col">Place in keyword search</th>
              <th scope="col">Place in meaning search</th>
              <th scope="col">Would search find it?</th>
              <th scope="col">Baseline</th>
              <th scope="col">Utility</th>
            </tr>
          </thead>
          <tbody>
            {proof.rows.map((row) => (
              <tr
                key={row.message_id}
                className={row.rank.search_would_miss ? "beyond" : undefined}
              >
                <td className="cell-mail">
                  <button
                    type="button"
                    className="mail-link"
                    onClick={() => onOpen(row.message_id)}
                  >
                    {row.subject || row.message_id}
                  </button>
                  <span className="mail-meta">
                    {person(row.sender)}, {day(row.sent_at)}
                  </span>
                  {row.role && (
                    <span className={`role role-${row.role}`}>
                      {ROLE_TEXT[row.role]}
                    </span>
                  )}
                </td>
                <td>
                  <Place rank={row.rank.text_rank} top={top} none="no match" />
                </td>
                <td>
                  {row.rank.semantic === false ? (
                    <span className="place place-out">not measured</span>
                  ) : (
                    <Place
                      rank={row.rank.semantic_rank}
                      top={top}
                      none="no match"
                    />
                  )}
                </td>
                <td>
                  <Found verdict={verdictOf(row, top)} top={top} />
                </td>
                <td>
                  <Did agent="baseline" row={row} />
                </td>
                <td>
                  <Did agent="utility" row={row} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        A place is the better of two searches: one with the words of the mail
        that started the run, one with the words of the goal. Only mail sent
        before that mail is counted. What the answer key says about a mail comes
        from the test case, not from an agent.
      </p>
    </section>
  );
}

const ROLE_TEXT = {
  critical: "The answer key says this mail matters",
  superseded: "The answer key says this mail is outdated",
  noise: "The answer key says this mail misleads",
};

function verdictOf(row: ProofRow, top: number): Verdict {
  if (row.rank.search_would_miss) {
    return "missed";
  }
  const inTop = (rank: number | null | undefined) =>
    typeof rank === "number" && rank <= top;
  if (inTop(row.rank.text_rank) || inTop(row.rank.semantic_rank)) {
    return "found";
  }
  return "unknown";
}

function headline(proof: Proof, top: number): string {
  const rows = proof.rows;
  if (rows.length === 0) {
    return "Neither agent used a mail, and the answer key names none.";
  }
  const missed = rows.filter((row) => row.rank.search_would_miss);
  if (proof.semantic_model === null) {
    return "Only keyword search was measured, so no mail is called missed.";
  }
  if (missed.length === 0) {
    return `Search would have found all of them: every mail here is in the top ${top} of at least one search.`;
  }
  const by = (list: ProofRow[], agent: AgentName) =>
    list.filter((row) => row[agent].retrieved).length;
  const matters = missed.filter((row) => row.role === "critical");
  const many = missed.length === 1 ? "1 mail is" : `${missed.length} mails are`;
  let text = `${many} outside the top ${top} of both searches, so ordinary search would miss ${missed.length === 1 ? "it" : "them"}. The utility agent found ${by(missed, "utility")}, the baseline ${by(missed, "baseline")}.`;
  if (matters.length > 0) {
    text += ` The answer key says ${matters.length} of them ${matters.length === 1 ? "matters" : "matter"}: utility found ${by(matters, "utility")}, baseline ${by(matters, "baseline")}.`;
  } else {
    text +=
      " The answer key does not say that any of them matters, so finding them proves nothing yet.";
  }
  return text;
}

function Place(props: {
  rank: number | null | undefined;
  top: number;
  none: string;
}) {
  const { rank } = props;
  if (typeof rank !== "number") {
    return <span className="place place-out">{props.none}</span>;
  }
  return (
    <span className={rank <= props.top ? "place" : "place place-out"}>
      <b>{rank.toLocaleString("en-US")}</b>
      {rank <= props.top ? `, in the top ${props.top}` : ""}
    </span>
  );
}

function Found({ verdict, top }: { verdict: Verdict; top: number }) {
  if (verdict === "missed") {
    return <span className="found found-no">No. Search misses it</span>;
  }
  if (verdict === "found") {
    return <span className="found">Yes, in the top {top}</span>;
  }
  return <span className="found found-unknown">Not known</span>;
}

// What an agent did with the mail. The baseline reads all mail a search
// returns. The utility agent only reads the mail it keeps.
function Did({ agent, row }: { agent: AgentName; row: ProofRow }) {
  const { retrieved, cited } = row[agent];
  if (retrieved && cited) {
    return <span className="did did-cited">Used it in its brief</span>;
  }
  if (retrieved) {
    return (
      <span className="did">
        {agent === "baseline"
          ? "Read it, did not use it"
          : "Kept it, did not use it"}
      </span>
    );
  }
  return (
    <span className="did did-none">
      {agent === "baseline" ? "Never saw it" : "Did not keep it"}
    </span>
  );
}
