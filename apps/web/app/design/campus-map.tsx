import type { SampleEvent } from "./sample-events";
import styles from "./concepts.module.css";

const PLACES = [
  { name: "North Spine", x: 42, y: 29 },
  { name: "The Hive", x: 56, y: 61 },
  { name: "South Spine", x: 78, y: 42 },
  { name: "Sports Centre", x: 23, y: 70 },
];

export function CampusMap({
  events,
  area,
  onAreaChange,
}: {
  events: SampleEvent[];
  area: string;
  onAreaChange: (area: string) => void;
}) {
  return (
    <section className={styles.map} aria-label="Illustrative campus event map">
      <svg
        className={styles.mapDrawing}
        viewBox="0 0 800 700"
        preserveAspectRatio="xMidYMid slice"
        aria-hidden="true"
      >
        <rect width="800" height="700" fill="var(--map-ground)" />
        <path
          d="M0 0H800V104C670 105 664 238 583 200S478 67 377 130 264 38 160 112 45 182 0 148ZM0 456C105 366 160 409 191 469S291 513 282 700H0ZM582 700C489 616 599 531 620 429S743 339 800 402V700Z"
          fill="var(--map-green)"
        />
        <path
          d="M-30 367C120 360 102 184 267 185S521 135 584 270 635 424 830 352M140 -30C154 105 235 179 233 276S250 472 387 523 557 590 557 730M-30 626C161 666 174 547 336 565S563 477 725 525 858 628 858 628"
          fill="none"
          stroke="var(--map-road-edge)"
          strokeWidth="26"
        />
        <path
          d="M-30 367C120 360 102 184 267 185S521 135 584 270 635 424 830 352M140 -30C154 105 235 179 233 276S250 472 387 523 557 590 557 730M-30 626C161 666 174 547 336 565S563 477 725 525 858 628 858 628"
          fill="none"
          stroke="var(--map-road)"
          strokeWidth="19"
        />
        <path
          d="M343 195L411 228 461 383 406 441 318 326ZM453 382L535 332 596 383 563 487 480 464Z"
          fill="var(--map-road)"
          stroke="var(--map-road-edge)"
          strokeWidth="4"
        />
        <g
          fill="var(--map-building)"
          stroke="var(--map-building-edge)"
          strokeWidth="2"
        >
          <rect
            x="280"
            y="121"
            width="86"
            height="25"
            rx="4"
            transform="rotate(-13 280 121)"
          />
          <rect
            x="320"
            y="153"
            width="118"
            height="22"
            rx="4"
            transform="rotate(-13 320 153)"
          />
          <rect
            x="283"
            y="228"
            width="37"
            height="79"
            rx="4"
            transform="rotate(-18 283 228)"
          />
          <rect
            x="343"
            y="244"
            width="25"
            height="97"
            rx="4"
            transform="rotate(-18 343 244)"
          />
          <rect
            x="397"
            y="257"
            width="39"
            height="72"
            rx="4"
            transform="rotate(-18 397 257)"
          />
          <rect
            x="465"
            y="266"
            width="72"
            height="29"
            rx="4"
            transform="rotate(18 465 266)"
          />
          <rect
            x="486"
            y="305"
            width="95"
            height="25"
            rx="4"
            transform="rotate(18 486 305)"
          />
          <rect
            x="530"
            y="355"
            width="48"
            height="58"
            rx="4"
            transform="rotate(18 530 355)"
          />
          <rect x="305" y="472" width="60" height="33" rx="4" />
          <rect
            x="615"
            y="590"
            width="60"
            height="26"
            rx="4"
            transform="rotate(16 615 590)"
          />
          <rect x="105" y="415" width="36" height="26" rx="4" />
          <rect x="180" y="471" width="45" height="30" rx="4" />
          <rect x="63" y="147" width="46" height="23" rx="4" />
        </g>
        <g
          fill="var(--map-building)"
          stroke="var(--map-building-edge)"
          strokeWidth="2"
        >
          <circle cx="432" cy="423" r="19" />
          <circle cx="458" cy="416" r="19" />
          <circle cx="447" cy="446" r="19" />
          <circle cx="473" cy="440" r="19" />
        </g>
        <rect
          x="108"
          y="489"
          width="117"
          height="70"
          rx="35"
          fill="var(--map-sport)"
        />
        <rect
          x="124"
          y="501"
          width="85"
          height="46"
          rx="23"
          fill="none"
          stroke="white"
          strokeWidth="3"
        />
        <path d="M158 512V538M147 525H169" stroke="white" strokeWidth="2" />
        <path
          d="M687 160C743 153 762 180 737 211S669 213 669 190 667 170 687 160Z"
          fill="var(--map-water)"
        />
        <g fill="var(--map-tree)">
          {[70, 95, 127, 624, 649, 677, 720, 750].map((x, i) => (
            <circle
              key={x}
              cx={x}
              cy={i < 3 ? 275 + i * 27 : 440 + (i % 3) * 31}
              r={11 + (i % 2) * 4}
            />
          ))}
        </g>
        <g
          fill="var(--map-label)"
          fontFamily="Arial, sans-serif"
          fontSize="12"
          letterSpacing="1"
        >
          <text x="184" y="122" transform="rotate(55 184 122)">
            NANYANG AVENUE
          </text>
          <text x="556" y="219" transform="rotate(51 556 219)">
            NANYANG DRIVE
          </text>
          <text x="373" y="574" transform="rotate(-17 373 574)">
            CAMPUS WALK
          </text>
          <text x="54" y="382" fontSize="13" letterSpacing="0">
            Campus green
          </text>
        </g>
      </svg>
      <span className={styles.mapNorth} aria-hidden="true">
        ↑<small>N</small>
      </span>
      <div className={styles.mapHeading}>
        <span className={styles.mapStatusDot} />
        {area === "all" ? "Around campus" : area}
        {area !== "all" && (
          <button
            onClick={() => onAreaChange("all")}
            aria-label="Clear place filter"
          >
            ×
          </button>
        )}
      </div>
      {PLACES.map((place) => {
        const count = events.filter(
          (event) => event.place === place.name,
        ).length;
        if (!count) return null;
        return (
          <button
            key={place.name}
            className={`${styles.mapPin} ${area === place.name ? styles.selectedPin : ""}`}
            style={{ left: `${place.x}%`, top: `${place.y}%` }}
            aria-label={`${place.name}, ${count} ${count === 1 ? "event" : "events"}`}
            aria-pressed={area === place.name}
            onClick={() =>
              onAreaChange(area === place.name ? "all" : place.name)
            }
          >
            <span>{count}</span>
            <strong>{place.name}</strong>
          </button>
        );
      })}
      <p className={styles.mapCaption}>
        Illustrative campus layout · sample events
      </p>
    </section>
  );
}
