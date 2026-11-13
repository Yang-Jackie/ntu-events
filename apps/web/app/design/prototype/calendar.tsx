"use client";

import { useEffect, useRef, type CSSProperties } from "react";

import {
  buildWeek,
  DAY,
  FIRST_HOUR,
  LAST_HOUR,
  mondayOf,
  type Band,
  type Block,
} from "./calendar-layout";
import { PLACE_BY_CODE } from "./data";
import { Icon } from "./icons";
import styles from "./prototype.module.css";
import {
  addDays,
  clockText,
  dayNumber,
  dayParts,
  longDate,
  shortDate,
  type Clock,
  type Row,
} from "./time";

function tone(row: Row) {
  if (row.occurrence.status) return "changed";
  if (row.state === "on-now") return "lamp";
  if (row.state === "soon") return "soon";
  if (row.state === "ended" || row.state === "past") return "past";
  return "moon";
}

function blockLabel(row: Row, text: string) {
  const place = row.occurrence.placeCode
    ? PLACE_BY_CODE.get(row.occurrence.placeCode)?.shortName
    : row.occurrence.mode === "ONLINE"
      ? "Online"
      : "Place not confirmed";
  return `${row.event.title}, ${shortDate(row.occurrence.startDate)}, ${text}, ${place}`;
}

function BlockButton({
  block,
  hourHeight,
  selected,
  onSelect,
}: {
  block: Block;
  hourHeight: number;
  selected: boolean;
  onSelect: (row: Row) => void;
}) {
  const { row } = block;
  const top = ((block.start - FIRST_HOUR * 60) * hourHeight) / 60;
  const height = Math.max(26, ((block.end - block.start) * hourHeight) / 60);
  const showPlace = height >= 64;
  const lines = Math.max(
    1,
    Math.floor((height - 30 - (showPlace ? 16 : 0)) / 17),
  );
  const start = clockText(block.start, true);
  const time = block.openEnd
    ? `${start}, end not announced`
    : `${start} to ${clockText(block.end % DAY, true)}`;
  const place = row.occurrence.placeCode
    ? PLACE_BY_CODE.get(row.occurrence.placeCode)?.shortName
    : row.occurrence.mode === "ONLINE"
      ? "Online"
      : undefined;
  return (
    <button
      type="button"
      className={styles.block}
      data-tone={tone(row)}
      data-open-end={block.openEnd || undefined}
      data-selected={selected || undefined}
      aria-pressed={selected}
      aria-label={blockLabel(row, time)}
      style={
        {
          top,
          height,
          left: `calc(${(block.column / block.columns) * 100}% + 2px)`,
          width: `calc(${(block.span / block.columns) * 100}% - 4px)`,
          "--lines": lines,
        } as CSSProperties
      }
      onClick={() => onSelect(row)}
    >
      <span className={styles.blockTime}>
        {row.occurrence.status === "POSTPONED"
          ? "Postponed"
          : row.occurrence.status === "CANCELLED"
            ? "Cancelled"
            : start}
      </span>
      <strong>{row.event.title}</strong>
      {place && showPlace && <span className={styles.blockPlace}>{place}</span>}
    </button>
  );
}

function BandButton({
  band,
  selected,
  onSelect,
  style,
}: {
  band: Band;
  selected: boolean;
  onSelect: (row: Row) => void;
  style?: CSSProperties;
}) {
  return (
    <button
      type="button"
      className={styles.band}
      data-tone={tone(band.row)}
      data-selected={selected || undefined}
      aria-pressed={selected}
      aria-label={blockLabel(band.row, band.label)}
      style={style}
      onClick={() => onSelect(band.row)}
    >
      <strong>{band.row.event.title}</strong>
      <span>{band.label}</span>
    </button>
  );
}

function HourGutter({ hourHeight }: { hourHeight: number }) {
  return (
    <div className={styles.gutter} aria-hidden="true">
      {Array.from({ length: LAST_HOUR - FIRST_HOUR }, (_, index) => (
        <span key={index} style={{ top: index * hourHeight }}>
          {index === 0 ? "" : clockText((FIRST_HOUR + index) * 60, true)}
        </span>
      ))}
    </div>
  );
}

function useInitialScroll(
  clock: Clock,
  days: string[],
  hourHeight: number,
  key: string,
) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const anchor = days.includes(clock.date)
      ? Math.max(FIRST_HOUR * 60, clock.minutes - 90)
      : 8 * 60;
    ref.current?.scrollTo({
      top: ((anchor - FIRST_HOUR * 60) * hourHeight) / 60,
    });
    // Scroll once per week or day shown, not on every selection.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return ref;
}

function NowLine({ clock, hourHeight }: { clock: Clock; hourHeight: number }) {
  if (clock.minutes < FIRST_HOUR * 60) return null;
  return (
    <div
      className={styles.nowLine}
      style={{ top: ((clock.minutes - FIRST_HOUR * 60) * hourHeight) / 60 }}
      aria-hidden="true"
    />
  );
}

export function CalendarWeek({
  rows,
  weekStart,
  clock,
  selectedKey,
  onSelect,
}: {
  rows: Row[];
  weekStart: string;
  clock: Clock;
  selectedKey: string | null;
  onSelect: (row: Row) => void;
}) {
  const hourHeight = 46;
  const dates = Array.from({ length: 7 }, (_, index) =>
    addDays(weekStart, index),
  );
  const { bands, days } = buildWeek(rows, weekStart);
  const scrollRef = useInitialScroll(clock, dates, hourHeight, weekStart);
  return (
    <div className={styles.week}>
      <div className={styles.weekHead}>
        <span />
        {dates.map((date) => {
          const { weekday, day } = dayParts(date);
          return (
            <div
              key={date}
              data-today={date === clock.date || undefined}
              data-past={dayNumber(date) < dayNumber(clock.date) || undefined}
            >
              <span>{weekday}</span>
              <strong>{day}</strong>
            </div>
          );
        })}
      </div>
      {bands.length > 0 && (
        <div className={styles.bands}>
          {bands.map((band) => (
            <BandButton
              key={band.row.key}
              band={band}
              selected={band.row.key === selectedKey}
              onSelect={onSelect}
              style={{ gridColumn: `${band.from + 2} / ${band.to + 3}` }}
            />
          ))}
        </div>
      )}
      <div ref={scrollRef} className={styles.weekScroll}>
        <div
          className={styles.weekGrid}
          style={{ height: (LAST_HOUR - FIRST_HOUR) * hourHeight }}
        >
          <HourGutter hourHeight={hourHeight} />
          {dates.map((date, index) => (
            <div
              key={date}
              className={styles.dayColumn}
              role="group"
              aria-label={longDate(date)}
              data-today={date === clock.date || undefined}
              data-past={dayNumber(date) < dayNumber(clock.date) || undefined}
              style={{ "--hour": `${hourHeight}px` } as CSSProperties}
            >
              {days[index]!.map((block) => (
                <BlockButton
                  key={block.row.key}
                  block={block}
                  hourHeight={hourHeight}
                  selected={block.row.key === selectedKey}
                  onSelect={onSelect}
                />
              ))}
              {date === clock.date && (
                <NowLine clock={clock} hourHeight={hourHeight} />
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function CalendarDay({
  rows,
  weekStart,
  day,
  clock,
  selectedKey,
  onSelect,
}: {
  rows: Row[];
  weekStart: string;
  day: string;
  clock: Clock;
  selectedKey: string | null;
  onSelect: (row: Row) => void;
}) {
  const hourHeight = 54;
  const index = dayNumber(day) - dayNumber(weekStart);
  const { bands, days } = buildWeek(rows, weekStart);
  const dayBands = bands.filter(
    (band) => band.from <= index && band.to >= index,
  );
  const scrollRef = useInitialScroll(clock, [day], hourHeight, day);
  return (
    <div ref={scrollRef} className={styles.dayView}>
      <h2 className={styles.dayTitle}>{longDate(day)}</h2>
      {dayBands.length > 0 && (
        <div className={styles.dayBands}>
          {dayBands.map((band) => (
            <BandButton
              key={band.row.key}
              band={band}
              selected={band.row.key === selectedKey}
              onSelect={onSelect}
            />
          ))}
        </div>
      )}
      <div
        className={styles.dayGrid}
        style={{ height: (LAST_HOUR - FIRST_HOUR) * hourHeight }}
      >
        <HourGutter hourHeight={hourHeight} />
        <div
          className={styles.dayColumn}
          style={{ "--hour": `${hourHeight}px` } as CSSProperties}
        >
          {(days[index] ?? []).map((block) => (
            <BlockButton
              key={block.row.key}
              block={block}
              hourHeight={hourHeight}
              selected={block.row.key === selectedKey}
              onSelect={onSelect}
            />
          ))}
          {day === clock.date && (
            <NowLine clock={clock} hourHeight={hourHeight} />
          )}
        </div>
      </div>
    </div>
  );
}

export function CalendarToolbar({
  weekStart,
  today,
  day,
  counts,
  onWeek,
  onDay,
}: {
  weekStart: string;
  today: string;
  day: string;
  counts: number[];
  onWeek: (weekStart: string) => void;
  onDay: (day: string) => void;
}) {
  const end = addDays(weekStart, 6);
  const thisWeek = mondayOf(today);
  return (
    <div className={styles.calToolbar}>
      <div className={styles.weekNav}>
        <button
          type="button"
          aria-label="Previous week"
          onClick={() => onWeek(addDays(weekStart, -7))}
        >
          <Icon name="back" size={18} />
        </button>
        <button
          type="button"
          aria-label="Next week"
          onClick={() => onWeek(addDays(weekStart, 7))}
        >
          <span className={styles.flip}>
            <Icon name="back" size={18} />
          </span>
        </button>
        <h1>
          {dayParts(weekStart).day} to {dayParts(end).day}{" "}
          {longDate(end).split(" ").at(-1)}
        </h1>
        {weekStart !== thisWeek && (
          <button
            type="button"
            className={styles.thisWeek}
            onClick={() => onWeek(thisWeek)}
          >
            This week
          </button>
        )}
      </div>
      <nav className={styles.dayPicker} aria-label="Choose a day">
        {counts.map((count, index) => {
          const date = addDays(weekStart, index);
          const { weekday, day: number } = dayParts(date);
          return (
            <button
              key={date}
              type="button"
              aria-pressed={date === day}
              aria-label={`${longDate(date)}: ${count} ${count === 1 ? "event" : "events"}`}
              data-today={date === today || undefined}
              onClick={() => onDay(date)}
            >
              <span>{weekday.slice(0, 2)}</span>
              <strong>{number}</strong>
              <i data-count={Math.min(count, 3)} aria-hidden="true" />
            </button>
          );
        })}
      </nav>
      <div className={styles.calLegend} aria-hidden="true">
        <span data-tone="lamp">On now</span>
        <span data-tone="soon">Starting soon</span>
        <span data-tone="moon">Later</span>
        <span data-tone="open">End not announced</span>
      </div>
    </div>
  );
}
