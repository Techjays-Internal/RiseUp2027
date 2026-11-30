// Tools: plain, static functions over the synthetic data. No AI in here.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const people = JSON.parse(readFileSync(join(root, 'data', 'people.json'), 'utf8'));
const projects = JSON.parse(readFileSync(join(root, 'data', 'projects.json'), 'utf8'));

const projectName = (id) => projects.find((p) => p.id === id)?.name ?? id;

// Percent of a person's time booked on a given date (YYYY-MM-DD strings compare correctly).
function bookedOn(person, date) {
  return person.allocations
    .filter((a) => a.start <= date && a.end >= date)
    .reduce((sum, a) => sum + a.percent, 0);
}

function isValidDate(s) {
  return typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s);
}

export const toolSpecs = [
  {
    name: 'get_person',
    description: "Look up one person by name: role, skills, leaving date, and current projects with % and end dates.",
    args: { name: 'string, full or first name' },
  },
  {
    name: 'find_people',
    description:
      'Find people with a skill who have at least free_percent of their time free on the given date. Excludes people who have left by then. Use free_percent 0 to list everyone with the skill.',
    args: {
      skill: 'string, e.g. "Node.js"',
      free_percent: 'number 0-100, how much free time is needed (0 = any)',
      date: 'YYYY-MM-DD, the date they must be free on',
    },
  },
];

export const tools = {
  get_person({ name }) {
    if (!name) throw new Error('name is required');
    const q = String(name).toLowerCase();
    const matches = people.filter((p) => p.name.toLowerCase().includes(q));
    if (matches.length === 0) return { found: false, message: `No person matching "${name}"` };
    return matches.map((p) => ({
      name: p.name,
      role: p.role,
      skills: p.skills,
      leaving_date: p.leaving_date,
      projects: p.allocations.map((a) => ({
        project: projectName(a.project),
        percent: a.percent,
        start: a.start,
        end: a.end,
      })),
    }));
  },

  find_people({ skill, free_percent, date }) {
    if (!skill) throw new Error('skill is required');
    if (!isValidDate(date)) throw new Error('date must be YYYY-MM-DD');
    const need = Number(free_percent);
    if (!(need >= 0 && need <= 100)) throw new Error('free_percent must be a number from 0 to 100');

    const s = String(skill).toLowerCase();
    return people
      .filter((p) => p.skills.some((k) => k.toLowerCase() === s))
      .filter((p) => !p.leaving_date || p.leaving_date > date)
      .map((p) => ({ name: p.name, role: p.role, free_percent: 100 - bookedOn(p, date) }))
      .filter((p) => p.free_percent >= need);
  },
};
