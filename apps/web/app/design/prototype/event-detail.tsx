"use client";

import { useEffect, useRef } from "react";

import { PLACE_BY_CODE, type Occurrence } from "./data";
import { Icon } from "./icons";
import { MiniMap } from "./mini-map";
import type { MarkerTone } from "./night-map";
import styles from "./prototype.module.css";
import {
  clockText,
  dayHeading,
  longDate,
  minutesOf,
  registrationCue,
  shortDate,
  stateText,
  timeState,
  type Clock,
  type Row,
} from "./time";

function whenText(occurrence: Occurrence, today: string) {
  const day = dayHeading(occurrence.startDate, today);
  const label = ["Today", "Tomorrow", "Yesterday"].includes(day)
    ? day
    : shortDate(occurrence.startDate);
  if (!occurrence.startTime) return `${label}, time not announced`;
  const start = clockText(minutesOf(occurrence.startTime), true);
  if (!occurrence.endTime) return `${label}, from ${start}`;
  const end = clockText(minutesOf(occurrence.endTime), true);
  if (occurrence.endDate && occurrence.endDate !== occurrence.startDate)
    return `${label} ${start} to ${shortDate(occurrence.endDate)} ${end}`;
  return `${label}, ${start} to ${end}`;
}

export function EventDetail({
  row,
  clock,
  back,
  onClose,
  placeAction,
  showMiniMap = false,
  takeFocus = true,
  onNotice,
}: {
  row: Row;
  clock: Clock;
  back?: { label: string; onClick: () => void };
  onClose?: () => void;
  placeAction: { label: string; onClick: (code: string) => void };
  showMiniMap?: boolean;
  takeFocus?: boolean;
  onNotice: (text: string) => void;
}) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const { event, occurrence } = row;
  const place = occurrence.placeCode
    ? PLACE_BY_CODE.get(occurrence.placeCode)
    : undefined;
  const state = stateText(row, clock);
  const registration = registrationCue(event.registration, clock);
  const canSignUp =
    event.registration.kind === "required" &&
    event.registration.status === "OPEN" &&
    registration.text !== "Sign-up deadline passed";

  const tone: MarkerTone =
    occurrence.status || row.state === "ended" || row.state === "past"
      ? "past"
      : row.state === "on-now"
        ? "lamp"
        : row.state === "soon"
          ? "soon"
          : "moon";

  useEffect(() => {
    if (takeFocus) headingRef.current?.focus({ preventScroll: true });
  }, [row.key, takeFocus]);

  const sample = (what: string) =>
    onNotice(`Sample event. The live app opens ${what} here.`);

  return (
    <article className={styles.detail} aria-labelledby="detail-title">
      {back && (
        <button type="button" className={styles.back} onClick={back.onClick}>
          <Icon name="back" size={18} />
          {back.label}
        </button>
      )}
      {onClose && (
        <button
          type="button"
          className={styles.closeDetail}
          aria-label="Close details"
          onClick={onClose}
        >
          <Icon name="close" />
        </button>
      )}
      <p className={styles.kind}>
        {event.format}, {event.topic.toLowerCase()}
      </p>
      <h2 id="detail-title" ref={headingRef} tabIndex={-1}>
        {event.title}
      </h2>
      <p className={styles.organizer}>{event.organizer}</p>
      {state && (
        <p
          className={styles.detailState}
          data-tone={
            occurrence.status || row.state === "ended"
              ? "muted"
              : row.state === "on-now"
                ? "lamp"
                : row.state === "soon"
                  ? "soon"
                  : undefined
          }
        >
          {state}
        </p>
      )}

      <dl className={styles.facts}>
        <div>
          <dt>When</dt>
          <dd>
            <strong>{whenText(occurrence, clock.date)}</strong>
            <span>{longDate(occurrence.startDate)}</span>
          </dd>
        </div>
        <div>
          <dt>Where</dt>
          <dd>
            {occurrence.mode === "ONLINE" ? (
              <>
                <strong>Online</strong>
                <span>{event.onlineAccess}</span>
              </>
            ) : place ? (
              <>
                <strong>{place.name}</strong>
                <span>{occurrence.rawLocation}</span>
                {showMiniMap && <MiniMap place={place} tone={tone} />}
                <button
                  type="button"
                  className={styles.inlineAction}
                  onClick={() => placeAction.onClick(place.code)}
                >
                  <Icon name="pin" size={16} />
                  {placeAction.label}
                </button>
              </>
            ) : (
              <>
                <strong>Not on the map</strong>
                <span>The announcement says “{occurrence.rawLocation}”.</span>
                <span className={styles.factNote}>
                  This wording doesn&apos;t match a campus building we know, so
                  the event has no map pin.
                </span>
              </>
            )}
            {occurrence.mode === "HYBRID" && (
              <span className={styles.factNote}>
                Also online. {event.onlineAccess}
              </span>
            )}
          </dd>
        </div>
        <div>
          <dt>Sign-up</dt>
          <dd>
            <strong data-tone={registration.tone}>{registration.text}</strong>
            {event.registration.kind === "required" &&
              event.registration.note && <span>{event.registration.note}</span>}
            {event.registration.kind === "unknown" && (
              <span>Check the original announcement before you go.</span>
            )}
          </dd>
        </div>
        <div>
          <dt>For</dt>
          <dd>
            <strong>{event.audience}</strong>
          </dd>
        </div>
      </dl>

      <div className={styles.actions}>
        {canSignUp && (
          <a
            href="#sample"
            data-primary
            onClick={(click) => {
              click.preventDefault();
              sample("the organiser's sign-up page");
            }}
          >
            Open sign-up page
            <Icon name="external" size={17} />
          </a>
        )}
        <a
          href="#sample"
          data-primary={!canSignUp || undefined}
          onClick={(click) => {
            click.preventDefault();
            sample("the original announcement");
          }}
        >
          View original announcement
          <Icon name="external" size={17} />
        </a>
      </div>

      <section className={styles.about}>
        <h3>About</h3>
        <p>{event.description}</p>
      </section>

      {event.occurrences.length > 1 && (
        <section className={styles.sessions}>
          <h3>All {event.occurrences.length} sessions</h3>
          <ul>
            {event.occurrences.map((item) => {
              const itemState = timeState(item, clock);
              return (
                <li
                  key={item.id}
                  aria-current={item.id === occurrence.id || undefined}
                  data-ended={
                    itemState === "ended" || itemState === "past" || undefined
                  }
                >
                  {whenText(item, clock.date)}
                  {item.id === occurrence.id && <span>This session</span>}
                </li>
              );
            })}
          </ul>
        </section>
      )}

      <footer className={styles.provenance}>
        From a public announcement posted {shortDate(event.sourcePosted)}.
        Details can change, so check the original before you go.
      </footer>
    </article>
  );
}
