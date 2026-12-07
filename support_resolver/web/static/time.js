// Times for every page: the server stores UTC (ISO strings, usually without an offset); we always
// show them in India Standard Time, whatever the browser's own time zone is.
(function () {
  const ZONE = "Asia/Kolkata";
  const clock = new Intl.DateTimeFormat("en-IN", { timeZone: ZONE, hour: "numeric", minute: "2-digit", hour12: true });
  const dayKey = new Intl.DateTimeFormat("en-CA", { timeZone: ZONE, year: "numeric", month: "2-digit", day: "2-digit" });
  const dayLabel = new Intl.DateTimeFormat("en-IN", { timeZone: ZONE, day: "numeric", month: "short" });
  const full = new Intl.DateTimeFormat("en-IN", {
    timeZone: ZONE, weekday: "short", day: "numeric", month: "short", year: "numeric",
    hour: "numeric", minute: "2-digit", second: "2-digit", hour12: true,
  });

  // Milliseconds since the epoch; NaN for a missing or bad value. No offset means UTC.
  function parse(iso) {
    if (!iso) return NaN;
    const s = String(iso);
    const hasZone = /[zZ]$|[+-]\d\d:?\d\d$/.test(s);
    return Date.parse(hasZone || !s.includes("T") ? s : s + "Z");
  }

  // "4:05 pm IST", with the day in front when it is not today in IST.
  function ist(iso) {
    const t = parse(iso);
    if (isNaN(t)) return "";
    const d = new Date(t);
    const sameDay = dayKey.format(d) === dayKey.format(new Date());
    return (sameDay ? "" : dayLabel.format(d) + ", ") + clock.format(d) + " IST";
  }

  // "Tue, 8 Dec 2026, 4:05:12 pm IST", for tooltips.
  function istFull(iso) {
    const t = parse(iso);
    return isNaN(t) ? "" : full.format(new Date(t)) + " IST";
  }

  // "just now" or "12 min ago" within the hour, then the IST time.
  function rel(iso) {
    const t = parse(iso);
    if (isNaN(t)) return "";
    const s = (Date.now() - t) / 1000;
    if (s < 45) return "just now";
    if (s < 3600) return Math.max(1, Math.round(s / 60)) + " min ago";
    return ist(iso);
  }

  window.LarkspurTime = { parse, ist, istFull, rel };
})();
