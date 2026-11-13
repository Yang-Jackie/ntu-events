// Singapore wall-clock helpers for the prototype. Dates are "YYYY-MM-DD" and
// times "HH:MM", as the Event API returns them; no timezone conversion occurs.
import type { Occurrence, ProtoEvent, Registration } from "./data";

export type Clock = { date: string; minutes: number };

export type WhenId = "today" | "tomorrow" | "weekend" | "week" | "range";
export type When = { id: WhenId; from?: string; to?: string };

export type TimeState =
  | "on-now"
  | "started"
  | "soon"
  | "later-today"
  | "upcoming"
  | "ended"
  | "tba-today"
  | "tba"
  | "past";

const DAY = 1440;
const SOON = 120;
const WEEKDAYS = [
  "Sunday",
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
];
const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

export function dayNumber(date: string) {
  const [year = 0, month = 1, day = 1] = date.split("-").map(Number);
  return Date.UTC(year, month - 1, day) / 86_400_000;
}

export function addDays(date: string, days: number) {
  return new Date((dayNumber(date) + days) * 86_400_000)
    .toISOString()
    .slice(0, 10);
}

function parts(date: string) {
  const value = new Date(dayNumber(date) * 86_400_000);
  return {
    weekday: value.getUTCDay(),
    day: value.getUTCDate(),
    month: value.getUTCMonth(),
  };
}

export function minutesOf(time: string) {
  const [hours = 0, minutes = 0] = time.split(":").map(Number);
  return hours * 60 + minutes;
}

function absolute(date: string, minutes: number) {
  return dayNumber(date) * DAY + minutes;
}

function now(clock: Clock) {
  return absolute(clock.date, clock.minutes);
}

export function occurrenceSpan(occurrence: Occurrence) {
  if (!occurrence.startTime) return null;
  const start = absolute(occurrence.startDate, minutesOf(occurrence.startTime));
  if (!occurrence.endTime) return { start, end: null };
  let end = absolute(
    occurrence.endDate ?? occurrence.startDate,
    minutesOf(occurrence.endTime),
  );
  if (!occurrence.endDate && end <= start) end += DAY;
  return { start, end };
}

// "On now" requires both a start and an end; a missing end never implies the
// event is still running.
export function timeState(occurrence: Occurrence, clock: Clock): TimeState {
  const today = dayNumber(clock.date);
  const day = dayNumber(occurrence.startDate);
  const span = occurrenceSpan(occurrence);
  const current = now(clock);
  if (!span) return day < today ? "past" : day === today ? "tba-today" : "tba";
  if (span.end !== null) {
    if (current >= span.end) return "ended";
    if (current >= span.start) return "on-now";
  } else if (current >= span.start) {
    return day === today ? "started" : "past";
  }
  if (span.start - current <= SOON) return "soon";
  return day === today ? "later-today" : "upcoming";
}

export function isLive(state: TimeState) {
  return state === "on-now";
}

export function windowRange(when: When, today: string) {
  switch (when.id) {
    case "today":
      return { from: today, to: today };
    case "tomorrow":
      return { from: addDays(today, 1), to: addDays(today, 1) };
    case "weekend": {
      const weekday = parts(today).weekday;
      if (weekday === 0) return { from: today, to: today };
      const from = addDays(today, (6 - weekday + 7) % 7);
      return { from, to: addDays(from, 1) };
    }
    case "week":
      return { from: today, to: addDays(today, 6) };
    case "range": {
      const from = when.from ?? today;
      const to = when.to ?? from;
      return dayNumber(from) <= dayNumber(to)
        ? { from, to }
        : { from: to, to: from };
    }
  }
}

export type Row = {
  key: string;
  event: ProtoEvent;
  occurrence: Occurrence;
  day: string;
  continues: boolean;
  state: TimeState;
};

export function buildRows(
  events: ProtoEvent[],
  range: { from: string; to: string },
  clock: Clock,
) {
  const from = dayNumber(range.from);
  const to = dayNumber(range.to);
  const rows: Row[] = [];
  for (const event of events) {
    for (const occurrence of event.occurrences) {
      const start = dayNumber(occurrence.startDate);
      const end = occurrence.endDate ? dayNumber(occurrence.endDate) : start;
      if (start > to || end < from) continue;
      const continues = start < from;
      rows.push({
        key: occurrence.id,
        event,
        occurrence,
        day: continues ? range.from : occurrence.startDate,
        continues,
        state: timeState(occurrence, clock),
      });
    }
  }
  return rows.sort(
    (left, right) =>
      dayNumber(left.day) - dayNumber(right.day) ||
      Number(right.continues) - Number(left.continues) ||
      startMinutes(left) - startMinutes(right) ||
      left.event.title.localeCompare(right.event.title),
  );
}

function startMinutes(row: Row) {
  return row.occurrence.startTime
    ? minutesOf(row.occurrence.startTime)
    : Infinity;
}

export type Group = {
  id: string;
  title: string;
  tone?: "lamp" | "soon" | "moon";
  rows: Row[];
  collapsed?: boolean;
  day?: string;
};

const inactive = (row: Row) => !!row.occurrence.status;

export function groupRows(
  rows: Row[],
  range: { from: string; to: string },
  clock: Clock,
): Group[] {
  const groups: Group[] = [];
  const add = (group: Group) => group.rows.length && groups.push(group);

  if (range.from === range.to && range.from === clock.date) {
    const active = rows.filter((row) => !inactive(row));
    add({
      id: "now",
      title: "On now",
      tone: "lamp",
      rows: active.filter((row) => isLive(row.state)),
    });
    add({
      id: "started",
      title: "Started earlier",
      rows: active.filter((row) => row.state === "started"),
    });
    add({
      id: "soon",
      title: "Starting within 2 hours",
      tone: "soon",
      rows: active.filter((row) => row.state === "soon"),
    });
    add({
      id: "later",
      title: "Later today",
      tone: "moon",
      rows: active.filter((row) => row.state === "later-today"),
    });
    add({
      id: "tba",
      title: "Time not announced",
      rows: active.filter((row) => row.state === "tba-today"),
    });
    add({
      id: "changed",
      title: "Postponed or cancelled",
      rows: rows.filter(inactive),
    });
    add({
      id: "earlier",
      title: "Earlier today",
      rows: active.filter((row) => row.state === "ended"),
      collapsed: true,
    });
    return groups;
  }

  if (range.from === range.to) {
    const slot = (row: Row) => {
      if (row.continues) return "continues";
      if (!row.occurrence.startTime) return "tba";
      const minutes = minutesOf(row.occurrence.startTime);
      return minutes < 720
        ? "morning"
        : minutes < 1020
          ? "afternoon"
          : "evening";
    };
    for (const [id, title] of [
      ["continues", "Continuing from an earlier day"],
      ["morning", "Morning"],
      ["afternoon", "Afternoon"],
      ["evening", "Evening"],
      ["tba", "Time not announced"],
    ] as const)
      add({ id, title, rows: rows.filter((row) => slot(row) === id) });
    return groups;
  }

  // Across several days, today's finished events fold away after today.
  const ended = (row: Row) =>
    row.day === clock.date && row.state === "ended" && !inactive(row);
  for (
    let day = range.from;
    dayNumber(day) <= dayNumber(range.to);
    day = addDays(day, 1)
  ) {
    add({
      id: day,
      day,
      title: dayHeading(day, clock.date),
      rows: rows.filter((row) => row.day === day && !ended(row)),
    });
    if (day === clock.date)
      add({
        id: "earlier",
        title: "Earlier today",
        rows: rows.filter(ended),
        collapsed: true,
      });
  }
  return groups;
}

export function clockText(minutes: number, compact = false) {
  const hours = Math.floor(minutes / 60) % 24;
  const mins = minutes % 60;
  const suffix = hours < 12 ? "am" : "pm";
  const hour = hours % 12 || 12;
  if (compact && mins === 0) return `${hour} ${suffix}`;
  return `${hour}:${String(mins).padStart(2, "0")} ${suffix}`;
}

export function timeParts(time: string) {
  const [main = "", suffix = ""] = clockText(minutesOf(time)).split(" ");
  return { main, suffix };
}

export function dayHeading(date: string, today: string) {
  const offset = dayNumber(date) - dayNumber(today);
  if (offset === 0) return "Today";
  if (offset === 1) return "Tomorrow";
  if (offset === -1) return "Yesterday";
  const { weekday, day, month } = parts(date);
  return `${WEEKDAYS[weekday]} ${day} ${MONTHS[month]}`;
}

export function longDate(date: string) {
  const { weekday, day, month } = parts(date);
  return `${WEEKDAYS[weekday]} ${day} ${MONTHS[month]}`;
}

export function shortDate(date: string) {
  const { weekday, day, month } = parts(date);
  return `${WEEKDAYS[weekday]?.slice(0, 3)} ${day} ${MONTHS[month]?.slice(0, 3)}`;
}

export function dayParts(date: string) {
  const { weekday, day } = parts(date);
  return { weekday: WEEKDAYS[weekday]?.slice(0, 3) ?? "", day };
}

function relativeDay(date: string, today: string) {
  const offset = dayNumber(date) - dayNumber(today);
  return offset === 0 ? "today" : offset === 1 ? "tomorrow" : shortDate(date);
}

function duration(minutes: number) {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (!hours) return `${rest} min`;
  return rest ? `${hours} h ${rest} min` : `${hours} h`;
}

export function stateText(row: Row, clock: Clock): string | null {
  const { occurrence, state } = row;
  if (occurrence.status === "POSTPONED")
    return "Postponed. No new date announced";
  if (occurrence.status === "CANCELLED") return "Cancelled";
  const span = occurrenceSpan(occurrence);
  switch (state) {
    case "on-now": {
      const end = span?.end ?? 0;
      const endDate = new Date(Math.floor(end / DAY) * 86_400_000)
        .toISOString()
        .slice(0, 10);
      const day =
        endDate === clock.date ? "" : ` ${relativeDay(endDate, clock.date)}`;
      return `On now, until ${clockText(end % DAY, true)}${day}`;
    }
    case "started":
      return `Started at ${clockText((span?.start ?? 0) % DAY, true)}. End time not announced`;
    case "soon":
      return `Starts in ${duration((span?.start ?? 0) - now(clock))}`;
    case "ended":
      return "Ended";
    case "tba-today":
    case "tba":
      return "Time not announced";
    default:
      return null;
  }
}

export type Cue = { text: string; tone: "ember" | "muted" | "plain" };

export function registrationCue(registration: Registration, clock: Clock): Cue {
  if (registration.kind === "not-needed")
    return { text: "No sign-up needed", tone: "muted" };
  if (registration.kind === "unknown")
    return { text: "Sign-up details not given", tone: "muted" };
  if (registration.status === "CLOSED")
    return { text: "Sign-up closed", tone: "muted" };
  if (registration.status === "FULL")
    return { text: "Full, according to the announcement", tone: "muted" };
  if (registration.status === "NOT_OPEN")
    return { text: "Sign-up not open yet", tone: "plain" };
  if (!registration.closesDate)
    return { text: "Sign-up required", tone: "plain" };
  const closes = absolute(
    registration.closesDate,
    registration.closesTime ? minutesOf(registration.closesTime) : DAY - 1,
  );
  const remaining = closes - now(clock);
  if (remaining < 0) return { text: "Sign-up deadline passed", tone: "muted" };
  const time = registration.closesTime
    ? `${clockText(minutesOf(registration.closesTime), true)} `
    : "";
  const day = relativeDay(registration.closesDate, clock.date);
  return {
    text: `Sign up by ${time}${day}`,
    tone: remaining <= 2 * DAY ? "ember" : "plain",
  };
}
