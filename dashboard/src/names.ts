export const NAME_MAX = 40;

/** Same rule as the API (EndpointUpdate.name: 1–40 characters, not blank). */
export function validateName(raw: string): string | null {
  const name = raw.trim();
  if (!name) return "Name can't be empty.";
  if (name.length > NAME_MAX) return `Name must be ${NAME_MAX} characters or fewer.`;
  return null;
}
