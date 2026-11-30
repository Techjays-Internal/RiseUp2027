const active = new Set(
  (process.env.BUGS ?? "").split(",").map(Number).filter((n) => Number.isInteger(n) && n > 0),
);
export const bugOn = (n: number): boolean => active.has(n);
export const activeFlags = (): number[] => [...active];
