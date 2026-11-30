/**
 * Chart tokens. Validated with the dataviz palette checker on the white card surface:
 * brand #059669 + orange #eb6834 pass lightness, chroma, normal-vision and 3:1 contrast;
 * their CVD separation (6.6) is in the floor band, so wherever both appear together
 * the chart adds a second cue (direction from zero + signed labels).
 */
export const CHART = {
  surface: '#ffffff',
  series: '#059669', // brand emerald - primary series
  seriesWash: 'rgba(5, 150, 105, 0.10)', // area fill ~10%
  accent2: '#eb6834', // orange - waste / decline
  context: '#c9c8c0', // de-emphasised context series (raw daily values)
  grid: '#ececea', // hairline gridlines
  baseline: '#c3c2b7', // axis / zero line
  ink: '#18181b', // primary text
  inkSecondary: '#52514e',
  inkMuted: '#898781', // tick labels
}

export const FONT = 11
