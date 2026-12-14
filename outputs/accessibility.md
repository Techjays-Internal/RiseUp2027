# Accessibility of the dashboard

**Target:** WCAG 2.1 Level AA. This is the standard named in the US Department of Justice rule under ADA Title II (2024). It also covers Section 508, which uses WCAG 2.0 AA. The dashboard is an internal tool, so these laws may not strictly apply to it. They are used here as the benchmark.

## Automated scan

| What | Result | Evidence |
|---|---|---|
| axe-core 4.10 scan: WCAG 2.0, 2.1 and 2.2 (A and AA) plus best practices. Run in light and dark themes, at 1200px and 320px wide, with every card and section opened | 0 violations in all 4 runs | `outputs/accessibility_check.txt`, script `scripts/accessibility_check.js` |

An automated scan catches only part of WCAG. The manual checks below cover the rest of what applies to this page.

## Manual checks

| WCAG 2.1 criterion | How the page meets it |
|---|---|
| 1.1.1 Non-text content | No images. The coloured edges and chips are decorative, and each one sits beside its label in words |
| 1.3.1 Info and relationships | Headings in order (h1, then h2 per section, then h3 per lesson). The table has a caption and column headers. Filters are labelled |
| 1.4.1 Use of colour | Every lesson carries its type in words ("Winning play" or "Early failure trap"). Table cells say "✓ Seen" or "Not seen" |
| 1.4.3 Contrast (minimum) | All text checked by the scan at 4.5:1 or higher in both themes |
| 1.4.10 Reflow | Works at 320px wide with no sideways scrolling. The table stacks into labelled rows |
| 1.4.11 Non-text contrast | Buttons and focus outlines use 3:1 or higher against their background |
| 2.1.1 Keyboard | Every control is a native button, link, select or details element, so it works with Tab, Enter and Space |
| 2.4.1 Bypass blocks | A "Skip to the lessons" link appears on the first Tab |
| 2.4.3 Focus order | "Start here" links move focus to the lesson they open |
| 2.4.7 Focus visible | A 3px outline on every focused control, in a colour that shows on both light and dark backgrounds |
| 4.1.2 Name, role, value | "Details" buttons report expanded or collapsed (aria-expanded), and each one names its lesson for screen readers |
| 4.1.3 Status messages | Filter changes announce "Showing N lessons" to screen readers |
| 2.3.3 Animation (AAA, also met) | Smooth scrolling is turned off for anyone who asks for reduced motion |

**Not tested:** a full session with a screen reader (NVDA, JAWS or VoiceOver), done by a person. This is recommended before the page is used at scale.

## Sources

- US Department of Justice, ADA Title II web rule, 2024: https://www.ada.gov/resources/2024-03-08-web-rule/
- W3C, US accessibility policies (Section 508 and WCAG 2.0): https://www.w3.org/WAI/Policy/policy/united-states
- EDUCAUSE Review, "DOJ and HHS Extend Web Accessibility Deadlines to 2027–2028", June 2026: https://er.educause.edu/articles/2026/6/doj-and-hhs-extend-web-accessibility-deadlines-to-2027-2028
