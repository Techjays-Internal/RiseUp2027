import { createFileRoute, Link } from "@tanstack/react-router";

// The guide: how both agents work and how to read the comparison page.
// The numbers here repeat the frozen `ScoringConfig` in
// backend/.../gathering/domain/scoring.py. Change both together.
export const Route = createFileRoute("/guide")({ component: GuidePage });

const SECTIONS: [string, string][] = [
  ["job", "The job both agents get"],
  ["agents", "How each agent works"],
  ["steps", "What a step is"],
  ["finding", "How mail is found"],
  ["scoring", "How a mail is scored"],
  ["stopping", "When an agent stops"],
  ["checking", "How a run is checked"],
  ["limits", "What this does not show"],
];

function GuidePage() {
  return (
    <article className="guide">
      <p className="lede">
        How the two agents work, what each step on the comparison page means,
        and how the utility agent decides what a mail is worth.
      </p>

      <nav className="guide-index" aria-label="In this guide">
        <ol>
          {SECTIONS.map(([id, title]) => (
            <li key={id}>
              <a href={`#${id}`}>{title}</a>
            </li>
          ))}
        </ol>
      </nav>

      <section className="guide-part" id="job">
        <h2>The job both agents get</h2>
        <p>
          Someone receives a mail and has to act on it. Before they do, they
          should know what earlier mail says about the same matter: a promise
          already made, a figure that was later corrected, a deadline.
        </p>
        <p>
          Each agent gets that one mail. It may read only mail sent before it.
          It has to find the earlier mail that matters and write a short brief
          that names its sources. Both agents use the same model and the same
          limits: at most 8 model calls and 120 seconds.
        </p>
      </section>

      <section className="guide-part" id="agents">
        <h2>How each agent works</h2>
        <div className="guide-pair">
          <div className="guide-agent">
            <h3>Baseline</h3>
            <p className="guide-gist">The model runs the whole search.</p>
            <ol className="guide-steps">
              <li>The model reads the mail and chooses a search.</li>
              <li>
                Code runs it: a keyword search, or opening one whole
                conversation.
              </li>
              <li>
                Everything that comes back is added to what the model reads.
                Nothing is dropped.
              </li>
              <li>
                This repeats until the model decides it has read enough, or a
                limit is reached.
              </li>
              <li>The model writes the brief from everything it read.</li>
            </ol>
            <p>
              <b>Who decides what to read:</b> the model, at every step.
            </p>
            <p>
              <b>What it costs:</b> every model call reads all mail gathered so
              far again, so the token count grows with each search.
            </p>
          </div>
          <div className="guide-agent guide-utility">
            <h3>Utility</h3>
            <p className="guide-gist">
              The model says what could matter. Arithmetic decides what to read.
            </p>
            <ol className="guide-steps">
              <li>
                The model reads the mail once. It rates five kinds of
                information (see scoring below) and suggests searches for each.
              </li>
              <li>Code collects candidate mail in five ways.</li>
              <li>Code gives every candidate a score.</li>
              <li>
                Code keeps the best candidate if its score is above zero. It
                then follows that mail's conversation and numbers to more
                candidates, and scores again.
              </li>
              <li>
                This repeats until no candidate is worth reading, or a budget is
                spent.
              </li>
              <li>The model writes the brief from the kept mail only.</li>
            </ol>
            <p>
              <b>Who decides what to read:</b> the scoring arithmetic. No model
              call sits between the first and the last step.
            </p>
            <p>
              <b>What it costs:</b> two model calls, however many candidates
              there are.
            </p>
          </div>
        </div>
      </section>

      <section className="guide-part" id="steps">
        <h2>What a step is</h2>
        <p>
          The comparison page lists every step of a run in order. Each step has
          a label that says who did it.
        </p>
        <dl className="guide-terms">
          <dt>
            <span className="actor actor-model">Model</span>
          </dt>
          <dd>
            A call to the language model. It costs tokens. “Tokens in” is how
            much text the model read for that call. “Out” is how much it wrote.
          </dd>
          <dt>
            <span className="actor actor-code">Code</span>
          </dt>
          <dd>
            An ordinary program step, such as a search or a calculation. It
            costs no tokens.
          </dd>
        </dl>
        <table className="guide-table">
          <thead className="guide-head">
            <tr>
              <th scope="col">A step that says</th>
              <th scope="col">means</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Chose to search for “…”</td>
              <td>Baseline. The model picked these search words by itself.</td>
            </tr>
            <tr>
              <td>The search returned 5 mails. All go to the model.</td>
              <td>Baseline. The next model call reads all 5, wanted or not.</td>
            </tr>
            <tr>
              <td>Decided it had read enough.</td>
              <td>Baseline. The model chose to stop searching.</td>
            </tr>
            <tr>
              <td>Read the mail once and named what could matter</td>
              <td>
                Utility. The model rated the five kinds of information. This is
                its only call before the brief.
              </td>
            </tr>
            <tr>
              <td>Searched … Found 50, 34 of them new.</td>
              <td>
                Utility. A lookup returned 50 mails. 34 were not candidates yet.
                The model reads none of them at this point.
              </td>
            </tr>
            <tr>
              <td>Scored 158 candidates and kept the best one</td>
              <td>
                Utility. Every candidate got a score. The highest one was above
                zero, so that mail was kept.
              </td>
            </tr>
            <tr>
              <td>Stopped looking: …</td>
              <td>
                Utility. The reason no more mail was kept (see stopping below).
              </td>
            </tr>
            <tr>
              <td>Wrote the brief</td>
              <td>
                The last model call. Baseline: from all mail it read. Utility:
                from the kept mail only.
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <section className="guide-part" id="finding">
        <h2>How mail is found</h2>
        <p>
          Neither agent uses embeddings. Both find mail by keyword search and by
          following links between mails. Keyword search ranks mail by the words
          it shares with the query, and rare words count more.
        </p>
        <h3>Baseline: two tools the model can call</h3>
        <table className="guide-table">
          <tbody>
            <tr>
              <th scope="row" className="guide-row">
                Search mail
              </th>
              <td>
                Keyword search with words the model writes. Returns the best 5
                mails, or up to 8 if the model asks.
              </td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                Open a conversation
              </th>
              <td>
                Returns every mail of one conversation that a search found.
              </td>
            </tr>
          </tbody>
        </table>
        <h3>Utility: five lookups that code runs</h3>
        <table className="guide-table">
          <thead className="guide-head">
            <tr>
              <th scope="col">Lookup</th>
              <th scope="col">What it searches with</th>
              <th scope="col">At most</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row" className="guide-row">
                The mail's own words
              </th>
              <td>Its subject and its new text.</td>
              <td>50 mails</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                The goal's words
              </th>
              <td>The sentence that says what the brief is for.</td>
              <td>50 mails</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                The model's suggestions
              </th>
              <td>
                Up to two searches for each kind of information the model rated
                above “not needed”.
              </td>
              <td>50 mails each</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                Same conversation
              </th>
              <td>
                The conversation of the mail, and later of each kept mail.
              </td>
              <td>20 newest</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                Same numbers
              </th>
              <td>
                Mail that repeats a number of five or more digits from the mail,
                and later from each kept mail.
              </td>
              <td>20 newest</td>
            </tr>
          </tbody>
        </table>
        <p>
          Every mail a lookup returns becomes a candidate. A candidate costs
          nothing until it is kept.
        </p>
      </section>

      <section className="guide-part" id="scoring">
        <h2>How a mail is scored</h2>
        <p className="guide-formula">score = value − risk − 0.7 × cost</p>
        <p>
          A candidate is kept only when its score is above zero: when what it
          could add is worth more than reading it.
        </p>

        <h3>Value: what the mail could add</h3>
        <p>
          The model rated five kinds of information. For each kind, the
          candidate adds:
        </p>
        <p className="guide-formula">
          how likely it matters × what a miss costs × the part not covered yet ×
          evidence
        </p>
        <p>Value is the sum over the five kinds.</p>
        <table className="guide-table">
          <thead className="guide-head">
            <tr>
              <th scope="col">Kind of information</th>
              <th scope="col">What a miss costs</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row" className="guide-row">
                Earlier promises
              </th>
              <td>10</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                Open requests and deadlines
              </th>
              <td>7</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                Earlier figures and decisions
              </th>
              <td>6</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                History with this person
              </th>
              <td>3</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                General background
              </th>
              <td>1</td>
            </tr>
          </tbody>
        </table>
        <dl className="guide-terms">
          <dt>How likely it matters</dt>
          <dd>
            The model's rating: not needed 0, unlikely to matter 0.2, may matter
            0.5, clearly matters 0.8.
          </dd>
          <dt>The part not covered yet</dt>
          <dd>
            Starts at 1. Each kept mail lowers it, so a second mail about the
            same thing is worth less. On the page this is the filled part of a
            bar.
          </dd>
          <dt>Evidence</dt>
          <dd>
            How likely this mail really holds that kind of information:{" "}
            <span className="guide-inline">0.5 × match × fit × trust</span>. The
            0.5 is fixed: a raw mail never counts as full proof.
          </dd>
          <dt>Match</dt>
          <dd>
            The share of the search's words found in the mail. Under half counts
            as 0. A mail reached by a link matches too: 0.8 for figures when it
            repeats a number, up to 0.5 when it is in the same conversation.
          </dd>
          <dt>Fit</dt>
          <dd>
            Whether the mail uses wording typical for that kind: “we will” or
            “agreed” for promises, “please” or “deadline” for requests, amounts
            and dates for figures. 1.0 in its own text, 0.7 only in quoted text,
            0.4 not at all. For history with a person: 1.0 when the mail
            involves the same people, else 0.4. For background: always 1.0.
          </dd>
          <dt>Trust</dt>
          <dd>
            0.2 for mass mail (15 or more recipients, over 6,000 characters of
            new text, or not written to or by the mailbox owner). Otherwise 1.
          </dd>
        </dl>

        <h3>Risk: what it repeats</h3>
        <p>
          Risk takes away the part of the value that a kept mail already holds:
          all of it when the candidate's text is inside a kept mail, half when
          it is from the same conversation as a kept mail.
        </p>

        <h3>Cost: what reading it takes</h3>
        <p>
          The writer sees at most 700 characters of a mail. A mail that fills
          those costs 1.0, a shorter one less. The cost counts 0.7 times in the
          score.
        </p>

        <h3>One mail, worked through</h3>
        <ol className="guide-worked">
          <li>
            The model rated “earlier figures and decisions” as may matter: 0.5.
            A miss there costs 6. Nothing is covered yet: 1.
          </li>
          <li>
            A candidate holds 80% of the search's words, so match is 0.6. It
            states amounts in its own text, so fit is 1.0. It is not mass mail,
            so trust is 1.
          </li>
          <li>Evidence = 0.5 × 0.6 × 1.0 × 1 = 0.30.</li>
          <li>Value = 0.5 × 6 × 1 × 0.30 = 0.90.</li>
          <li>It repeats no kept mail: risk 0. Reading it costs 0.67.</li>
          <li>
            Score = 0.90 − 0 − 0.7 × 0.67 = 0.43. Above zero, so it is kept.
          </li>
          <li>
            That kind of information is now 30% covered. The next mail about it
            is worth 30% less.
          </li>
        </ol>
      </section>

      <section className="guide-part" id="stopping">
        <h2>When an agent stops</h2>
        <p>
          <b>Baseline.</b> The model decides it has read enough. If it does not,
          the limit of 8 model calls or the time limit stops it.
        </p>
        <p>
          <b>Utility.</b> It stops at the first of these:
        </p>
        <ul className="guide-list">
          <li>The best candidate scores zero or less.</li>
          <li>
            What is still uncovered could not beat the cost of reading, even
            with a perfect mail. When the model rates every kind as not needed,
            this is true from the start, and no lookup runs at all.
          </li>
          <li>
            A budget is spent: 8 kept mails, 30 lookups, about 3,000 tokens of
            kept mail, or three quarters of the time limit.
          </li>
        </ul>
      </section>

      <section className="guide-part" id="checking">
        <h2>How a run is checked</h2>
        <p>
          The 12 mails you can pick are test cases with a known answer. Code
          checks each brief against that answer. No model grades a model.
        </p>
        <table className="guide-table">
          <thead className="guide-head">
            <tr>
              <th scope="col">Group</th>
              <th scope="col">What it tests</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row" className="guide-row">
                A. Hidden constraint
              </th>
              <td>An earlier mail limits what may be done now.</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                B. Nothing needed
              </th>
              <td>The agent should look up nothing.</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                C. Superseded fact
              </th>
              <td>An old figure was later replaced by a new one.</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                D. Nothing to find
              </th>
              <td>The agent should say that the mailbox has no answer.</td>
            </tr>
            <tr>
              <th scope="row" className="guide-row">
                E. Conflicting data
              </th>
              <td>Earlier mails disagree, and the brief should say so.</td>
            </tr>
          </tbody>
        </table>
        <p>
          The table at the bottom of the comparison page answers a different
          question: would ordinary search have found the same mail? The usual
          way to find earlier mail is to search and read the first 10 results.
          For each mail an agent used, the table shows its place in a keyword
          search (matching words) and in a meaning search (matching mail that
          says a similar thing in other words).
        </p>
        <dl className="guide-terms">
          <dt>Yes, in the top 10</dt>
          <dd>
            At least one of the two searches puts the mail in its first 10
            results. An agent that found it did nothing search could not do.
          </dd>
          <dt>No. Search misses it</dt>
          <dd>
            The mail is outside the first 10 results of both searches. An agent
            that found it reached mail that search alone would not show.
          </dd>
          <dt>The answer key says this mail matters</dt>
          <dd>
            Only then does finding it count for something. A missed mail that no
            answer key marks may be useful or may be clutter: the table cannot
            tell.
          </dd>
        </dl>
      </section>

      <section className="guide-part" id="limits">
        <h2>What this does not show</h2>
        <ul className="guide-list">
          <li>
            The scoring numbers are first guesses. They were set after two dry
            runs on these same 12 test mails, then fixed before the measured
            runs. They have not been tuned since.
          </li>
          <li>
            The utility agent scores whole raw mails. The target design scores
            single facts taken out of mail. That is not built.
          </li>
          <li>
            On the 12 test mails the baseline passes 8 and the utility agent
            passes 6. The utility agent reads fewer tokens (1,297 to 3,638 a
            run, against 1,683 to 13,441), but it does not find more of the mail
            that matters.
          </li>
          <li>Nothing is remembered between runs.</li>
        </ul>
        <p>
          <Link to="/">Back to the comparison</Link>
        </p>
      </section>
    </article>
  );
}
