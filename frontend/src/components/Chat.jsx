import { EXAMPLES, REFUSALS } from "./AskForm.jsx";
import Progress, { AGENT } from "./Progress.jsx";
import Reply from "./Reply.jsx";

// The conversation: each question as your bubble and Mazhai's reply under it. Before the
// first question, a greeting with example questions.
export default function Chat({ thread, onExample }) {
  if (thread.length === 0) {
    return (
      <div className="welcome">
        <p className="bubble bot">
          Hi, I'm {AGENT}. Ask me about the weather in Chennai on any of the next 5 days: the highest and lowest
          temperature, the chance of rain and how much.
        </p>
        <div className="examples" role="group" aria-label="Example questions">
          {EXAMPLES.map((example) => (
            <button type="button" key={example.label} onClick={() => onExample(example)}>
              {example.label}
            </button>
          ))}
        </div>
        <p className="refusals">
          Or see what it turns down:{" "}
          {REFUSALS.map((example, i) => (
            <span key={example.label}>
              {i > 0 && " or "}
              <button type="button" onClick={() => onExample(example)}>
                {example.label}
              </button>
            </span>
          ))}
          .
        </p>
      </div>
    );
  }
  return (
    <ol className="thread">
      {thread.map((turn) => (
        <li key={turn.key}>
          <p className="bubble you">{turn.question}</p>
          {turn.progress ? (
            <Progress model={turn.progress.model} steps={turn.progress.steps} />
          ) : turn.error ? (
            <p className="error" role="alert">
              {turn.error}
            </p>
          ) : turn.result ? (
            <Reply result={turn.result} trace={turn.trace || []} />
          ) : null}
        </li>
      ))}
    </ol>
  );
}
