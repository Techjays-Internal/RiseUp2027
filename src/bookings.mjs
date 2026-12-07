// Bookings: the one action that changes something, and the agent's memory across runs.
// Approved bookings are saved to a JSON file; availability checks read them back,
// so after "book Arun on Project X" the next question sees Arun as busy.
import { existsSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const people = JSON.parse(readFileSync(join(root, 'data', 'people.json'), 'utf8'));
const projects = JSON.parse(readFileSync(join(root, 'data', 'projects.json'), 'utf8'));

// Evals point this at a throwaway file so every run starts clean.
export const BOOKINGS_FILE = process.env.BOOKINGS_FILE || join(root, 'memory', 'bookings.json');

export function loadBookings() {
  if (!existsSync(BOOKINGS_FILE)) return [];
  return JSON.parse(readFileSync(BOOKINGS_FILE, 'utf8'));
}

function saveBookings(list) {
  mkdirSync(dirname(BOOKINGS_FILE), { recursive: true });
  writeFileSync(BOOKINGS_FILE, JSON.stringify(list, null, 2));
}

const findPerson = (name) => people.filter((p) => p.name.toLowerCase().includes(String(name).toLowerCase()));
const findProject = (name) =>
  projects.find((p) => p.name.toLowerCase() === String(name).toLowerCase() || p.id === String(name).toLowerCase());

// Percent booked on a date, counting both the base data and saved bookings.
export function bookedOnWithMemory(person, date) {
  const base = person.allocations.filter((a) => a.start <= date && a.end >= date).reduce((s, a) => s + a.percent, 0);
  const extra = loadBookings()
    .filter((b) => b.person === person.name && b.start <= date && b.end >= date)
    .reduce((s, b) => s + b.percent, 0);
  return base + extra;
}

// Hard rules checked in code before anything is saved. Returns a list of problems.
export function checkBooking({ person, project, percent, start, end }) {
  const problems = [];
  const matches = findPerson(person);
  if (matches.length !== 1) problems.push(matches.length ? `"${person}" matches several people; use the full name` : `No person named "${person}"`);
  const proj = findProject(project);
  if (!proj) problems.push(`No project named "${project}"`);
  if (!(percent > 0 && percent <= 100)) problems.push('percent must be 1-100');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(start || '') || !/^\d{4}-\d{2}-\d{2}$/.test(end || '')) problems.push('start and end must be YYYY-MM-DD');
  else if (end < start) problems.push('end is before start');
  if (problems.length) return { problems };

  const p = matches[0];
  if (p.leaving_date && end >= p.leaving_date) problems.push(`${p.name} leaves on ${p.leaving_date}, before the booking ends`);
  // Check every date where the load can change: the start, and each allocation/booking boundary inside the range.
  const edges = new Set([start]);
  for (const a of [...p.allocations, ...loadBookings().filter((b) => b.person === p.name)]) {
    if (a.start >= start && a.start <= end) edges.add(a.start);
  }
  for (const d of edges) {
    const load = bookedOnWithMemory(p, d);
    if (load + percent > 100) {
      problems.push(`${p.name} is already ${load}% booked on ${d}; adding ${percent}% would be ${load + percent}%`);
      break;
    }
  }
  return { problems, person: p, project: proj };
}

export function saveBooking(args, approvedBy) {
  const { problems, person, project } = checkBooking(args);
  if (problems.length) return { booked: false, problems };
  const booking = {
    person: person.name,
    project: project.name,
    percent: args.percent,
    start: args.start,
    end: args.end,
    approved_by: approvedBy,
    saved_at: new Date().toISOString(),
  };
  saveBookings([...loadBookings(), booking]);
  return { booked: true, booking };
}
