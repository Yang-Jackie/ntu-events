// "When are you free?" in plain words: a student picks a part of the day and
// sees what fits. Nothing about their schedule is stored beyond the URL.
import { dayNumber, occurrenceSpan, type Clock, type Row } from "./time";

export type Part = "all" | "now" | "morning" | "afternoon" | "evening";

export const PART_HOURS: Record<
  "morning" | "afternoon" | "evening",
  [number, number]
> = {
  morning: [6 * 60, 12 * 60],
  afternoon: [12 * 60, 17 * 60],
  evening: [17 * 60, 24 * 60],
};

export const PART_LABELS: Record<Part, string> = {
  all: "All day",
  now: "Now",
  morning: "Morning",
  afternoon: "Afternoon",
  evening: "Evening",
};

export const isPart = (value: string | null): value is Part =>
  value !== null && value in PART_LABELS;

// An event fits a part of the day when it overlaps it. Without an announced
// end it only fits if it starts inside, since an earlier start may be over;
// without an announced time it can't be placed in any part.
export function overlaps(row: Row, day: string, from: number, to: number) {
  const span = occurrenceSpan(row.occurrence);
  if (!span) return false;
  const base = dayNumber(day) * 1440;
  const start = span.start - base;
  if (span.end === null) return start >= from && start < to;
  return start < to && span.end - base > from;
}

export function inPart(row: Row, part: Part, day: string, clock: Clock) {
  if (part === "all") return true;
  if (row.occurrence.status) return false;
  if (part === "now") return row.state === "on-now" || row.state === "soon";
  if (row.state === "ended") return false;
  // Today, only the part of the day that is still ahead counts.
  const [start, to] = PART_HOURS[part];
  const from = day === clock.date ? Math.max(start, clock.minutes) : start;
  return from < to && overlaps(row, day, from, to);
}

export function partCounts(rows: Row[], day: string, clock: Clock) {
  const count = (part: Part) =>
    new Set(
      rows
        .filter((row) => inPart(row, part, day, clock))
        .map((row) => row.event.id),
    ).size;
  return {
    all: count("all"),
    now: day === clock.date ? count("now") : 0,
    morning: count("morning"),
    afternoon: count("afternoon"),
    evening: count("evening"),
  } satisfies Record<Part, number>;
}
