// Week layout for the calendar: which events sit in the band above the hours
// and where timed events fall in each day column.
import {
  addDays,
  clockText,
  dayNumber,
  occurrenceSpan,
  shortDate,
  type Row,
} from "./time";

export const FIRST_HOUR = 6;
export const LAST_HOUR = 24;
export const DAY = 1440;
// Events at least this long sit in the band above the hours, so they don't
// squeeze every shorter event on the same day into a narrow column.
const LONG = 6 * 60;
const OPEN_END = 60;

export type Block = {
  row: Row;
  start: number;
  end: number;
  openEnd: boolean;
  column: number;
  columns: number;
  span: number;
};
export type Band = { row: Row; from: number; to: number; label: string };

export function mondayOf(date: string) {
  const weekday = new Date(dayNumber(date) * 86_400_000).getUTCDay();
  return addDays(date, -((weekday + 6) % 7));
}

function layout(blocks: Omit<Block, "column" | "columns" | "span">[]) {
  const sorted = [...blocks].sort(
    (left, right) => left.start - right.start || right.end - left.end,
  );
  const placed: Block[] = [];
  let cluster: Block[] = [];
  let columnEnds: number[] = [];
  let clusterEnd = -1;
  const close = () => {
    for (const block of cluster) block.columns = columnEnds.length;
    cluster = [];
    columnEnds = [];
  };
  for (const item of sorted) {
    if (item.start >= clusterEnd) close();
    let column = columnEnds.findIndex((end) => end <= item.start);
    if (column < 0) column = columnEnds.push(item.end) - 1;
    else columnEnds[column] = item.end;
    const block = { ...item, column, columns: 1, span: 1 };
    cluster.push(block);
    placed.push(block);
    clusterEnd = Math.max(clusterEnd, item.end);
  }
  close();
  // Let a block widen into neighbouring columns that are free at its time.
  for (const block of placed) {
    while (
      block.column + block.span < block.columns &&
      !placed.some(
        (other) =>
          other.columns === block.columns &&
          other.column === block.column + block.span &&
          other.start < block.end &&
          other.end > block.start,
      )
    )
      block.span += 1;
  }
  return placed;
}

export function buildWeek(rows: Row[], weekStart: string) {
  const first = dayNumber(weekStart);
  const clamp = (day: number) => Math.min(6, Math.max(0, day - first));
  const bands: Band[] = [];
  const days: Omit<Block, "column" | "columns" | "span">[][] = Array.from(
    { length: 7 },
    () => [],
  );
  for (const row of rows) {
    const { occurrence } = row;
    const span = occurrenceSpan(occurrence);
    const startDay = dayNumber(occurrence.startDate);
    if (!span) {
      bands.push({
        row,
        from: clamp(startDay),
        to: clamp(startDay),
        label: "Time not announced",
      });
      continue;
    }
    const end = span.end ?? span.start + OPEN_END;
    const endDay = Math.floor((end - 1) / DAY);
    if (endDay > startDay || (span.end !== null && end - span.start >= LONG)) {
      const start = clockText(span.start % DAY, true);
      const finish = clockText(end % DAY, true);
      bands.push({
        row,
        from: clamp(startDay),
        to: clamp(endDay),
        label:
          endDay > startDay
            ? `${shortDate(occurrence.startDate).slice(0, 3)} ${start} to ${shortDate(addDays(occurrence.startDate, endDay - startDay)).slice(0, 3)} ${finish}`
            : `${start} to ${finish}`,
      });
      continue;
    }
    const index = startDay - first;
    if (index < 0 || index > 6) continue;
    days[index]!.push({
      row,
      start: Math.max(FIRST_HOUR * 60, span.start % DAY),
      end: Math.min(LAST_HOUR * 60, ((end - 1) % DAY) + 1),
      openEnd: span.end === null,
    });
  }
  // One band for an event repeated on consecutive days at the same times.
  const merged: Band[] = [];
  for (const band of bands.sort((left, right) => left.from - right.from)) {
    const previous = merged.findLast(
      (item) =>
        item.row.event.id === band.row.event.id &&
        item.label.replace(" daily", "") === band.label &&
        item.to + 1 === band.from,
    );
    if (previous) {
      previous.to = band.to;
      if (!previous.label.endsWith(" daily")) previous.label += " daily";
    } else merged.push({ ...band });
  }
  return { bands: merged, days: days.map(layout) };
}
