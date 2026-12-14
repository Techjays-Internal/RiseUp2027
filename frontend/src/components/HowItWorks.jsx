import Legend from "./Legend.jsx";
import { AGENT } from "./Progress.jsx";

// The second page: what the agent does, where the numbers come from, and what the
// pictures mean.
export default function HowItWorks({ legend, status }) {
  return (
    <article className="how">
      <h1>How {AGENT} works</h1>
      <p className="lede">
        {AGENT} takes the published forecast for Chennai and corrects it by how wrong forecasts have been lately and on
        days like this one.
      </p>
      {status}

      <section>
        <h2>What happens when you ask</h2>
        <ol className="how-steps">
          <li>
            <strong>Reads the forecast</strong> for the day you ask about, as it was issued on the day you ask. Only
            Chennai, and only 1 to 5 days ahead.
          </li>
          <li>
            <strong>Checks the last 30 days</strong>: how far forecasts made the same number of days ahead were from
            what actually happened.
          </li>
          <li>
            <strong>Finds the 10 most similar past days</strong>: days whose forecast looked most like this one, and
            how wrong those forecasts turned out.
          </li>
          <li>
            <strong>Corrects the forecast</strong> using both, and says how sure it is. Safety checks keep the
            correction within 3 °C of the forecast and never let rain go below zero.
          </li>
        </ol>
      </section>

      <section>
        <h2>What the answer means</h2>
        <dl className="how-terms">
          <dt>Max and Min</dt>
          <dd>The corrected highest and lowest temperature for the day.</dd>
          <dt>Chance of rain</dt>
          <dd>
            How many of the 10 most similar past days had 2.5 mm of rain or more: low under 3, medium from 3 to 5, high
            from 6. The data has no rain probability of its own, so this is the honest count behind one.
          </dd>
          <dt>Rain</dt>
          <dd>The corrected amount, shown when it is half a millimetre or more.</dd>
          <dt>Confidence</dt>
          <dd>How closely the recent days and the similar days agree.</dd>
        </dl>
      </section>

      <Legend legend={legend} />

      <section>
        <h2>Models</h2>
        <p>
          The offline script takes the same steps with no AI and answers instantly. Claude, when it is switched on,
          decides the steps itself. If Claude fails, the offline script answers instead and the reply says so.
        </p>
      </section>
    </article>
  );
}
