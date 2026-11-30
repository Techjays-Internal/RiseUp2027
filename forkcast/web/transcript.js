// Live transcripts arrive as fragments (final=false), then the whole sentence again
// with final=true. Append fragments; let the final message replace them.
export function mergeTranscript(current, { text, final }) {
  return final ? text : current + text;
}
