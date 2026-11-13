"use client";

import type { ReactNode } from "react";

import { PLACE_BY_CODE, type Place } from "./data";
import { Icon } from "./icons";
import styles from "./prototype.module.css";
import {
  registrationCue,
  stateText,
  timeParts,
  type Clock,
  type Cue,
  type Group,
  type Row,
} from "./time";

export function LocationLine({ row }: { row: Row }) {
  const { occurrence } = row;
  const place = occurrence.placeCode
    ? PLACE_BY_CODE.get(occurrence.placeCode)
    : undefined;
  if (occurrence.mode === "ONLINE")
    return (
      <span className={styles.location}>
        <Icon name="online" size={16} />
        Online
      </span>
    );
  if (!place)
    return (
      <span className={styles.location} data-unplaced>
        <Icon name="unplaced" size={16} />
        {occurrence.rawLocation}
      </span>
    );
  return (
    <span className={styles.location}>
      <Icon name="pin" size={16} />
      <span>
        {occurrence.rawLocation}
        {occurrence.mode === "HYBRID" && (
          <span className={styles.alsoOnline}> and online</span>
        )}
      </span>
    </span>
  );
}

function cues(row: Row, clock: Clock) {
  const list: Cue[] = [];
  const state = stateText(row, clock);
  if (state)
    list.push({
      text: state,
      tone: row.occurrence.status || row.state === "ended" ? "muted" : "plain",
    });
  if (row.event.audience !== "All students")
    list.push({ text: `For ${row.event.audience}`, tone: "plain" });
  const registration = registrationCue(row.event.registration, clock);
  if (
    registration.tone === "ember" ||
    /closed|passed|Full/.test(registration.text)
  )
    list.push(registration);
  return list.slice(0, 2);
}

function TimeColumn({ row }: { row: Row }) {
  const { occurrence } = row;
  if (row.continues && occurrence.endTime) {
    const end = timeParts(occurrence.endTime);
    return (
      <span className={styles.time}>
        <span className={styles.timeNote}>until</span>
        <span className={styles.timeMain}>
          {end.main}
          <small>{end.suffix}</small>
        </span>
      </span>
    );
  }
  if (!occurrence.startTime)
    return (
      <span className={styles.time} data-tba>
        <span className={styles.timeMain}>TBA</span>
      </span>
    );
  const start = timeParts(occurrence.startTime);
  const end = occurrence.endTime ? timeParts(occurrence.endTime) : null;
  return (
    <span className={styles.time}>
      <span className={styles.timeMain}>
        {start.main}
        <small>{start.suffix}</small>
      </span>
      {end && (
        <span className={styles.timeNote}>
          to {end.main}
          {end.suffix !== start.suffix || occurrence.endDate
            ? ` ${end.suffix}`
            : ""}
        </span>
      )}
    </span>
  );
}

function EventRow({
  row,
  clock,
  hoveredPlace,
  selected,
  onOpen,
  onHover,
}: {
  row: Row;
  clock: Clock;
  hoveredPlace: string | null;
  selected: boolean;
  onOpen: (row: Row) => void;
  onHover: (code: string | null) => void;
}) {
  const code = row.occurrence.placeCode ?? null;
  const tone =
    row.occurrence.status || row.state === "ended" || row.state === "past"
      ? "past"
      : row.state === "on-now"
        ? "lamp"
        : row.state === "soon"
          ? "soon"
          : undefined;
  return (
    <li>
      <button
        type="button"
        className={styles.row}
        data-key={row.key}
        data-tone={tone}
        data-linked={(code && code === hoveredPlace) || undefined}
        data-selected={selected || undefined}
        aria-current={selected || undefined}
        onClick={() => onOpen(row)}
        onMouseEnter={() => onHover(code)}
        onMouseLeave={() => onHover(null)}
        onFocus={() => onHover(code)}
        onBlur={() => onHover(null)}
      >
        <TimeColumn row={row} />
        <span className={styles.rowBody}>
          <span className={styles.rowTitle}>{row.event.title}</span>
          <span className={styles.rowMeta}>
            {row.event.format} by {row.event.organizer}
          </span>
          <LocationLine row={row} />
          <span className={styles.cues}>
            {cues(row, clock).map((cue) => (
              <span key={cue.text} data-tone={cue.tone}>
                {cue.text}
              </span>
            ))}
          </span>
        </span>
      </button>
    </li>
  );
}

export function PlaceCard({
  place,
  count,
  windowLabel,
  onClear,
}: {
  place: Place;
  count: number;
  windowLabel: string;
  onClear: () => void;
}) {
  return (
    <section className={styles.placeCard} aria-label="Selected place">
      <div>
        <h2>{place.shortName}</h2>
        <button type="button" onClick={onClear}>
          <Icon name="close" size={16} />
          All places
        </button>
      </div>
      {place.name !== place.shortName && <p>{place.name}</p>}
      <p>
        {count} {count === 1 ? "event" : "events"} {windowLabel.toLowerCase()}.
        Online events and unconfirmed places aren&apos;t shown here.
      </p>
    </section>
  );
}

export function EventGroups({
  groups,
  clock,
  hoveredPlace,
  showEarlier,
  dense,
  selectedKey = null,
  onToggleEarlier,
  onOpen,
  onHover,
  onStep,
}: {
  groups: Group[];
  clock: Clock;
  hoveredPlace: string | null;
  showEarlier: boolean;
  dense: boolean;
  selectedKey?: string | null;
  onToggleEarlier: () => void;
  onOpen: (row: Row) => void;
  onHover: (code: string | null) => void;
  onStep?: (row: Row) => void;
}) {
  // In the inspector layout, arrow keys move through events and show each one.
  const visible = groups.flatMap((group) =>
    group.collapsed && !showEarlier ? [] : group.rows,
  );
  return (
    <div
      className={styles.groups}
      data-dense={dense || undefined}
      onKeyDown={(key) => {
        if (!onStep || (key.key !== "ArrowDown" && key.key !== "ArrowUp"))
          return;
        const current = (key.target as HTMLElement).dataset.key;
        const index = visible.findIndex((row) => row.key === current);
        if (index < 0) return;
        const next =
          visible[index + (key.key === "ArrowDown" ? 1 : -1)] ?? null;
        if (!next) return;
        key.preventDefault();
        onStep(next);
        key.currentTarget
          .querySelector<HTMLElement>(`[data-key="${CSS.escape(next.key)}"]`)
          ?.focus();
      }}
    >
      {groups.map((group) => {
        const collapsed = group.collapsed && !showEarlier;
        return (
          <section
            key={group.id}
            className={styles.group}
            id={group.day ? `day-${group.day}` : undefined}
            aria-labelledby={`group-${group.id}`}
          >
            <h3 id={`group-${group.id}`} data-tone={group.tone}>
              {group.title}
            </h3>
            {group.collapsed && (
              <button
                type="button"
                className={styles.earlierToggle}
                aria-expanded={!collapsed}
                onClick={onToggleEarlier}
              >
                {collapsed
                  ? `Show ${group.rows.length} that already ended`
                  : "Hide ended events"}
              </button>
            )}
            {!collapsed && (
              <ul>
                {group.rows.map((row) => (
                  <EventRow
                    key={row.key}
                    row={row}
                    clock={clock}
                    hoveredPlace={hoveredPlace}
                    selected={row.key === selectedKey}
                    onOpen={onOpen}
                    onHover={onHover}
                  />
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </div>
  );
}

export function LoadingRows() {
  return (
    <div className={styles.loading} role="status" aria-label="Loading events">
      {[0, 1, 2, 3, 4].map((item) => (
        <div key={item} className={styles.skeleton} aria-hidden="true">
          <span />
          <span>
            <i />
            <i />
          </span>
        </div>
      ))}
    </div>
  );
}

export function ListMessage({
  title,
  body,
  children,
}: {
  title: string;
  body: string;
  children?: ReactNode;
}) {
  return (
    <div className={styles.message} role="status">
      <h3>{title}</h3>
      <p>{body}</p>
      <div>{children}</div>
    </div>
  );
}
