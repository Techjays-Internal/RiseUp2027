import WeatherIcon from "./WeatherIcon.jsx";

// What each picture means, as the server defines it; the current answer's kind is marked.
export default function Legend({ legend, current }) {
  if (!legend?.legend?.length) return null;
  return (
    <section className="legend" aria-labelledby="legend-title">
      <h2 id="legend-title">What the pictures mean</h2>
      <ul>
        {legend.legend.map((item) => (
          <li key={item.kind} className={item.kind === current ? "current" : undefined} aria-current={item.kind === current || undefined}>
            <WeatherIcon kind={item.kind} />
            <span>
              <strong>{item.label}</strong>
              <span className="rule">{item.rule}</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="legend-note">
        Picked from the corrected values and the forecast wind for the day. {legend.source}. There is no cloud data,
        so dry days are not split into sunny and cloudy.
      </p>
    </section>
  );
}
