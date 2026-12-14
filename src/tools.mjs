// Tools: plain, static functions over the synthetic data. No AI in here.
// Exact logic (dates, percentages, who is free) lives here, never in the model.
import { readFileSync } from 'node:fs';
import { z } from 'zod';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { bookedOnWithMemory, loadBookings } from './bookings.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const people = JSON.parse(readFileSync(join(root, 'data', 'people.json'), 'utf8'));
const projects = JSON.parse(readFileSync(join(root, 'data', 'projects.json'), 'utf8'));

// Validate the data once at load (zod): a broken record fails loudly here,
// not as a confusing answer later.
const Day = z.string().regex(/^\d{4}-\d{2}-\d{2}$/);
const Person = z.object({
  id: z.string(), name: z.string().min(1), role: z.string(), skills: z.array(z.string()),
  leaving_date: Day.nullable(), notes: z.string().optional(),
  allocations: z.array(z.object({ project: z.string(), percent: z.number().min(1).max(100), start: Day, end: Day })),
});
z.array(Person).parse(people);

const projectName = (id) => projects.find((p) => p.id === id)?.name ?? id;

// Percent of a person's time booked on a given date, including bookings saved
// by earlier runs (the agent's memory). YYYY-MM-DD strings compare correctly.
const bookedOn = bookedOnWithMemory;

// Base allocations plus saved bookings, in one shape.
function allAllocations(person) {
  const saved = loadBookings()
    .filter((b) => b.person === person.name)
    .map((b) => ({ project: b.project, percent: b.percent, start: b.start, end: b.end, booked_by_agent: true }));
  return [...person.allocations.map((a) => ({ ...a, project: projectName(a.project) })), ...saved];
}

function nextDay(date) {
  const d = new Date(`${date}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

// First date on or after `date` when the person has at least `need`% free,
// or null if that never happens before they leave.
function freeFrom(person, date, need) {
  const candidates = [date, ...allAllocations(person).map((a) => nextDay(a.end)).filter((d) => d > date)].sort();
  for (const d of candidates) {
    if (person.leaving_date && d >= person.leaving_date) return null;
    if (100 - bookedOn(person, d) >= need) return d;
  }
  return null;
}

function isValidDate(s) {
  return typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s);
}

function allSkills() {
  return [...new Set(people.flatMap((p) => p.skills))].sort();
}

export const toolSpecs = [
  {
    name: 'list_skills',
    description:
      'List every skill and every role that exists in the team, with how many people have each. Call this first when you are not sure of the exact skill name (e.g. the manager says "QA" or "backend").',
    args: {},
  },
  {
    name: 'get_person',
    description: "Look up one person by name: role, skills, leaving date, and current projects with % and end dates.",
    args: { name: 'string, full or first name' },
  },
  {
    name: 'find_people',
    description:
      'Find people with a skill (exact name from list_skills) and their availability. Returns "free_on_date": people with at least free_percent free on the date, and "free_later": people who are busy on the date but become free enough later, with the date they become free. Excludes people who have left. Use free_percent 0 to list everyone with the skill.',
    args: {
      skill: 'string, exact skill name, e.g. "Node.js" or "Playwright"',
      free_percent: 'number 0-100, how much free time is needed (0 = any)',
      date: 'YYYY-MM-DD, the date they must be free on',
    },
  },
];

export const tools = {
  list_skills() {
    const count = (key) =>
      Object.fromEntries(
        [...new Set(people.flatMap((p) => [p[key]].flat()))]
          .sort()
          .map((v) => [v, people.filter((p) => [p[key]].flat().includes(v)).length]),
      );
    return { skills: count('skills'), roles: count('role') };
  },

  get_person({ name }) {
    if (!name) throw new Error('name is required');
    const q = String(name).toLowerCase();
    const matches = people.filter((p) => p.name.toLowerCase().includes(q));
    if (matches.length === 0) return { found: false, message: `No person matching "${name}". Do not guess who they are.` };
    return matches.map((p) => ({
      name: p.name,
      role: p.role,
      skills: p.skills,
      leaving_date: p.leaving_date,
      projects: allAllocations(p),
      ...(p.notes ? { notes: p.notes } : {}),
    }));
  },

  find_people({ skill, free_percent, date }) {
    if (!skill) throw new Error('skill is required');
    if (!isValidDate(date)) throw new Error('date must be YYYY-MM-DD');
    const need = Number(free_percent);
    if (!(need >= 0 && need <= 100)) throw new Error('free_percent must be a number from 0 to 100');

    const s = String(skill).toLowerCase();
    const withSkill = people.filter((p) => p.skills.some((k) => k.toLowerCase() === s));
    if (withSkill.length === 0) {
      return {
        error: `No skill named "${skill}". Use an exact skill name.`,
        known_skills: allSkills(),
      };
    }

    const free_on_date = [];
    const free_later = [];
    for (const p of withSkill) {
      if (p.leaving_date && p.leaving_date <= date) continue;
      const freeNow = 100 - bookedOn(p, date);
      if (freeNow >= need) {
        free_on_date.push({ name: p.name, role: p.role, free_percent: freeNow });
      } else {
        const from = freeFrom(p, date, need);
        if (from) free_later.push({ name: p.name, role: p.role, free_percent_on_date: freeNow, free_enough_from: from });
      }
    }
    free_later.sort((a, b) => a.free_enough_from.localeCompare(b.free_enough_from));
    return { skill, date, free_percent_needed: need, free_on_date, free_later };
  },
};
