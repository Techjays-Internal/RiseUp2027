// Small drawings for each kind of day, in the page's palette. Decorative: the label beside the
// picture says the same thing in words.

const CLOUD = "M18 42a10 10 0 0 1 2-19.8A14 14 0 0 1 46 24a9 9 0 0 1 0 18Z";

function Sun({ cx = 32, cy = 32, r = 11 }) {
  const rays = [0, 45, 90, 135, 180, 225, 270, 315].map((deg) => {
    const a = (deg * Math.PI) / 180;
    return (
      <line
        key={deg}
        x1={cx + Math.cos(a) * (r + 4)}
        y1={cy + Math.sin(a) * (r + 4)}
        x2={cx + Math.cos(a) * (r + 9)}
        y2={cy + Math.sin(a) * (r + 9)}
      />
    );
  });
  return (
    <g className="wi-sun">
      <g className="wi-rays">{rays}</g>
      <circle cx={cx} cy={cy} r={r} />
    </g>
  );
}

function Drops({ xs }) {
  return (
    <g className="wi-drops">
      {xs.map((x) => (
        <line key={x} x1={x} y1="47" x2={x - 3} y2="56" />
      ))}
    </g>
  );
}

function Thermometer({ hot }) {
  return (
    <g className={`wi-thermo ${hot ? "hot" : "cool"}`}>
      <rect x="44" y="24" width="8" height="26" rx="4" className="wi-tube" />
      <circle cx="48" cy="52" r="6.5" className="wi-bulb" />
      <rect x="46.5" y={hot ? 30 : 42} width="3" height={hot ? 20 : 8} rx="1.5" className="wi-level" />
    </g>
  );
}

const DRAWINGS = {
  dry: <Sun />,
  hot: (
    <>
      <Sun cx={26} cy={30} r={10} />
      <Thermometer hot />
    </>
  ),
  cool: (
    <>
      <Sun cx={24} cy={28} r={8} />
      <Thermometer />
    </>
  ),
  light: (
    <>
      <Sun cx={44} cy={20} r={8} />
      <path d={CLOUD} className="wi-cloud" />
      <Drops xs={[26, 38]} />
    </>
  ),
  rain: (
    <>
      <path d={CLOUD} className="wi-cloud" />
      <Drops xs={[22, 31, 40, 49]} />
    </>
  ),
  heavy: (
    <>
      <path d={CLOUD} className="wi-cloud dark" />
      <Drops xs={[18, 25, 32, 39, 46, 53]} />
    </>
  ),
  storm: (
    <>
      <path d={CLOUD} className="wi-cloud dark" />
      <Drops xs={[20, 27, 48, 55]} />
      <polygon points="36,40 28,52 34,52 30,62 43,48 37,48 41,40" className="wi-bolt" />
    </>
  ),
  windy: (
    <>
      <Sun cx={46} cy={18} r={7} />
      <g className="wi-wind">
        <path d="M8 30h28a6 6 0 1 0-6-6" />
        <path d="M8 40h38a6 6 0 1 1-6 6" />
        <path d="M8 50h20" />
      </g>
    </>
  ),
};

export default function WeatherIcon({ kind }) {
  return (
    <svg className="weather-icon" viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      {DRAWINGS[kind] || DRAWINGS.dry}
    </svg>
  );
}
