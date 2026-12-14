export const SPEC_PATH: string;
export const SCHEMA_OUT: string;
export const EXAMPLES_OUT: string;
export function generateSchema(): Promise<string>;
export function generateExamples(): string;
