// Fictional events for design review, never canonical event data. Field names
// loosely follow the published Event API so the prototype maps onto it later.
// Building points are copied from the reviewed venues/geography.json snapshot.

export type AttendanceMode = "IN_PERSON" | "ONLINE" | "HYBRID";

export type Place = {
  code: string;
  name: string;
  shortName: string;
  latitude: number;
  longitude: number;
};

export type Occurrence = {
  id: string;
  startDate: string;
  startTime?: string;
  endDate?: string;
  endTime?: string;
  mode: AttendanceMode;
  placeCode?: string;
  // Source wording, kept separate from the resolved place.
  rawLocation: string;
  status?: "POSTPONED" | "CANCELLED";
};

export type Registration =
  | { kind: "not-needed" }
  | { kind: "unknown" }
  | {
      kind: "required";
      status: "OPEN" | "CLOSED" | "FULL" | "NOT_OPEN";
      closesDate?: string;
      closesTime?: string;
      note?: string;
    };

export type ProtoEvent = {
  id: string;
  title: string;
  organizer: string;
  format: string;
  topic: string;
  audience: string;
  description: string;
  occurrences: Occurrence[];
  registration: Registration;
  onlineAccess?: string;
  sourcePosted: string;
};

export const PLACES: Place[] = [
  {
    code: "NS",
    name: "North Spine",
    shortName: "North Spine",
    latitude: 1.3464429,
    longitude: 103.6808884,
  },
  {
    code: "LHS",
    name: "UOB Innovation Hub (The Hive)",
    shortName: "The Hive",
    latitude: 1.3432334,
    longitude: 103.6827198,
  },
  {
    code: "LHN",
    name: "The Arc",
    shortName: "The Arc",
    latitude: 1.3475531,
    longitude: 103.6816056,
  },
  {
    code: "SRC",
    name: "Sports and Recreation Centre",
    shortName: "Sports Centre",
    latitude: 1.3486226,
    longitude: 103.688562,
  },
  {
    code: "NYA",
    name: "Nanyang Auditorium",
    shortName: "Nanyang Auditorium",
    latitude: 1.3440996,
    longitude: 103.6800878,
  },
  {
    code: "ADM",
    name: "School of Art, Design and Media",
    shortName: "ADM",
    latitude: 1.34929,
    longitude: 103.6840044,
  },
  {
    code: "YG",
    name: "Yunnan Garden",
    shortName: "Yunnan Garden",
    latitude: 1.3441051,
    longitude: 103.6850873,
  },
  {
    code: "HALL2",
    name: "Hall 2",
    shortName: "Hall 2",
    latitude: 1.3487971,
    longitude: 103.6855893,
  },
  {
    code: "THE_QUAD",
    name: "The Quad",
    shortName: "The Quad",
    latitude: 1.3449084,
    longitude: 103.6798638,
  },
  {
    code: "SSC",
    name: "Student Services Centre",
    shortName: "Student Services",
    latitude: 1.3452834,
    longitude: 103.6833561,
  },
  {
    code: "INNOVATION_CENTRE",
    name: "NTU Innovation Centre",
    shortName: "Innovation Centre",
    latitude: 1.3483101,
    longitude: 103.681619,
  },
  {
    code: "CHC",
    name: "Chinese Heritage Centre",
    shortName: "Heritage Centre",
    latitude: 1.3438049,
    longitude: 103.6840064,
  },
];

export const PLACE_BY_CODE = new Map(
  PLACES.map((place) => [place.code, place]),
);

const daily = (
  id: string,
  dates: string[],
  startTime: string,
  endTime: string,
  placeCode: string,
  rawLocation: string,
): Occurrence[] =>
  dates.map((date, index) => ({
    id: `${id}-${index + 1}`,
    startDate: date,
    startTime,
    endTime,
    mode: "IN_PERSON",
    placeCode,
    rawLocation,
  }));

export const EVENTS: ProtoEvent[] = [
  {
    id: "coffee",
    title: "Coffee and conversation between classes",
    organizer: "Campus Coffee Circle",
    format: "Social",
    topic: "Community",
    audience: "All students",
    description:
      "Drop in for a coffee and meet people from other schools. Come for ten minutes or stay the whole afternoon. First-years and exchange students are especially welcome.",
    occurrences: [
      {
        id: "coffee-1",
        startDate: "2026-10-13",
        startTime: "15:00",
        endTime: "17:00",
        mode: "IN_PERSON",
        placeCode: "NS",
        rawLocation: "North Spine Plaza, café seating by the library",
      },
    ],
    registration: { kind: "not-needed" },
    sourcePosted: "2026-10-11",
  },
  {
    id: "jam",
    title: "Bring-your-own-instrument jam",
    organizer: "Open Mic Collective",
    format: "Social",
    topic: "Music",
    audience: "All students",
    description:
      "An open, unplugged jam on the lawn. Guitars, ukuleles, hand drums and voices all welcome. The announcement gives a start time but no finish time.",
    occurrences: [
      {
        id: "jam-1",
        startDate: "2026-10-13",
        startTime: "14:00",
        mode: "IN_PERSON",
        placeCode: "THE_QUAD",
        rawLocation: "The Quad lawn",
      },
    ],
    registration: { kind: "not-needed" },
    sourcePosted: "2026-10-12",
  },
  {
    id: "badminton",
    title: "Open badminton for all levels",
    organizer: "Shuttle Social",
    format: "Sports session",
    topic: "Sports",
    audience: "All students",
    description:
      "Casual doubles with rotating partners. Rackets are available to borrow, and beginners are paired with someone who has played before. Pick either session.",
    occurrences: [
      {
        id: "badminton-1",
        startDate: "2026-10-13",
        startTime: "16:00",
        endTime: "18:00",
        mode: "IN_PERSON",
        placeCode: "SRC",
        rawLocation: "SRC Sports Hall 1",
      },
      {
        id: "badminton-2",
        startDate: "2026-10-16",
        startTime: "16:00",
        endTime: "18:00",
        mode: "IN_PERSON",
        placeCode: "SRC",
        rawLocation: "SRC Sports Hall 1",
      },
    ],
    registration: {
      kind: "required",
      status: "OPEN",
      note: "Sign up for one session through the club's form.",
    },
    sourcePosted: "2026-10-09",
  },
  {
    id: "clay",
    title: "Make your first clay cup",
    organizer: "Student Makers",
    format: "Workshop",
    topic: "Arts and design",
    audience: "All students",
    description:
      "Shape a cup by hand and glaze it to collect next week. No experience needed; clay and tools are provided. Wear clothes you don't mind getting dusty.",
    occurrences: [
      {
        id: "clay-1",
        startDate: "2026-10-13",
        startTime: "17:30",
        endTime: "19:00",
        mode: "IN_PERSON",
        placeCode: "LHS",
        rawLocation: "The Hive, level 2 makerspace",
      },
    ],
    registration: {
      kind: "required",
      status: "CLOSED",
      closesDate: "2026-10-13",
      closesTime: "12:00",
      note: "The announcement mentions a short waitlist at the door.",
    },
    sourcePosted: "2026-10-08",
  },
  {
    id: "print",
    title: "Prints and zines: student exhibition",
    organizer: "Print Studio Society",
    format: "Exhibition",
    topic: "Arts and design",
    audience: "All students",
    description:
      "Risograph prints, zines and posters made by students this semester. Walk through at your own pace; most pieces are for sale and the makers are around in the afternoons.",
    occurrences: daily(
      "print",
      ["2026-10-12", "2026-10-13", "2026-10-14", "2026-10-15", "2026-10-16"],
      "10:00",
      "18:00",
      "ADM",
      "ADM foyer gallery",
    ),
    registration: { kind: "not-needed" },
    sourcePosted: "2026-10-07",
  },
  {
    id: "study",
    title: "Late-night study jam with supper",
    organizer: "Hall 2 Academic Committee",
    format: "Study session",
    topic: "Learning",
    audience: "Hall 2 residents",
    description:
      "Quiet study tables, a whiteboard room for group work, and supper at 11 pm. The announcement says it is for Hall 2 residents.",
    occurrences: [
      {
        id: "study-1",
        startDate: "2026-10-13",
        startTime: "21:00",
        endTime: "23:59",
        mode: "IN_PERSON",
        placeCode: "HALL2",
        rawLocation: "Hall 2 common lounge",
      },
    ],
    registration: { kind: "not-needed" },
    sourcePosted: "2026-10-12",
  },
  {
    id: "grants",
    title: "Breakfast briefing: funding for student projects",
    organizer: "Student Life Office",
    format: "Talk",
    topic: "Community",
    audience: "All students",
    description:
      "A short briefing on small grants for student-led projects, followed by questions over breakfast.",
    occurrences: [
      {
        id: "grants-1",
        startDate: "2026-10-13",
        startTime: "09:00",
        endTime: "10:00",
        mode: "IN_PERSON",
        placeCode: "SSC",
        rawLocation: "Student Services Centre, level 2 seminar room",
      },
    ],
    registration: { kind: "unknown" },
    sourcePosted: "2026-10-10",
  },
  {
    id: "ai-research",
    title: "AI for research, without the jargon",
    organizer: "Research Skills Collective",
    format: "Talk",
    topic: "Technology",
    audience: "All students",
    description:
      "A practical conversation about using AI tools carefully in research: what they are good at, where they mislead, and how to check their work. Bring a question from your own project.",
    occurrences: [
      {
        id: "ai-research-1",
        startDate: "2026-10-14",
        startTime: "18:00",
        endTime: "20:00",
        mode: "IN_PERSON",
        placeCode: "NS",
        rawLocation: "LT2A, North Spine",
      },
    ],
    registration: {
      kind: "required",
      status: "OPEN",
      closesDate: "2026-10-13",
      closesTime: "18:00",
    },
    sourcePosted: "2026-10-06",
  },
  {
    id: "cv",
    title: "CV clinic: a fresh pair of eyes",
    organizer: "Student Career Circle",
    format: "Workshop",
    topic: "Careers",
    audience: "Undergraduates",
    description:
      "Small-group feedback on structure and clarity. Have your CV open and ready to share your screen.",
    occurrences: [
      {
        id: "cv-1",
        startDate: "2026-10-14",
        startTime: "12:00",
        endTime: "13:00",
        mode: "ONLINE",
        rawLocation: "Online",
      },
    ],
    registration: {
      kind: "required",
      status: "OPEN",
      closesDate: "2026-10-14",
      closesTime: "09:00",
    },
    onlineAccess: "The meeting link is sent after you sign up.",
    sourcePosted: "2026-10-09",
  },
  {
    id: "fair",
    title: "Sustainability careers fair",
    organizer: "Green Careers Network",
    format: "Fair",
    topic: "Careers",
    audience: "All students",
    description:
      "Meet around twenty organisations working on energy, food and climate. Bring a few printed CVs; some booths are taking internship applications on the day.",
    occurrences: [
      {
        id: "fair-1",
        startDate: "2026-10-14",
        startTime: "11:00",
        endTime: "16:00",
        mode: "IN_PERSON",
        placeCode: "NS",
        rawLocation: "North Spine Plaza",
      },
    ],
    registration: { kind: "not-needed" },
    sourcePosted: "2026-10-05",
  },
  {
    id: "boardgames",
    title: "Board games night",
    organizer: "Tabletop Club",
    format: "Social",
    topic: "Community",
    audience: "All students",
    description:
      "Learn a new game or teach one you love. The announcement names its usual spot but not a building we can place on the map.",
    occurrences: [
      {
        id: "boardgames-1",
        startDate: "2026-10-14",
        startTime: "19:00",
        endTime: "22:00",
        mode: "IN_PERSON",
        rawLocation: "Our usual spot at Canteen B",
      },
    ],
    registration: { kind: "not-needed" },
    sourcePosted: "2026-10-12",
  },
  {
    id: "fireside",
    title: "Founders' fireside chat: building a first product",
    organizer: "Entrepreneurship Society",
    format: "Talk",
    topic: "Entrepreneurship",
    audience: "All students",
    description:
      "Two alumni founders talk about their first year, followed by open questions. Join in person, or watch the livestream.",
    occurrences: [
      {
        id: "fireside-1",
        startDate: "2026-10-15",
        startTime: "19:00",
        endTime: "20:30",
        mode: "HYBRID",
        placeCode: "INNOVATION_CENTRE",
        rawLocation: "NTU Innovation Centre, event space",
      },
    ],
    registration: {
      kind: "required",
      status: "OPEN",
      closesDate: "2026-10-15",
      closesTime: "12:00",
    },
    onlineAccess: "Livestream link in the original announcement.",
    sourcePosted: "2026-10-08",
  },
  {
    id: "film",
    title: "Thursday film night",
    organizer: "Campus Film Circle",
    format: "Screening",
    topic: "Film",
    audience: "All students",
    description:
      "A screening followed by an informal conversation. The film's title is in the original announcement.",
    occurrences: [
      {
        id: "film-1",
        startDate: "2026-10-15",
        startTime: "19:30",
        endTime: "21:30",
        mode: "IN_PERSON",
        placeCode: "NYA",
        rawLocation: "Nanyang Auditorium",
      },
    ],
    registration: { kind: "not-needed" },
    sourcePosted: "2026-10-10",
  },
  {
    id: "swap",
    title: "Thrift and clothes swap",
    organizer: "Zero Waste Society",
    format: "Market",
    topic: "Sustainability",
    audience: "All students",
    description:
      "Bring clean clothes you no longer wear and take home something new. The organisers have postponed this and have not announced a new date.",
    occurrences: [
      {
        id: "swap-1",
        startDate: "2026-10-15",
        startTime: "12:00",
        endTime: "15:00",
        mode: "IN_PERSON",
        placeCode: "CHC",
        rawLocation: "Chinese Heritage Centre courtyard",
        status: "POSTPONED",
      },
    ],
    registration: { kind: "not-needed" },
    sourcePosted: "2026-10-04",
  },
  {
    id: "photo",
    title: "Campus photo walk",
    organizer: "Student Photography Circle",
    format: "Workshop",
    topic: "Arts and design",
    audience: "All students",
    description:
      "A relaxed walk for phones and cameras alike. The announcement gives the date but no time or meeting point yet.",
    occurrences: [
      {
        id: "photo-1",
        startDate: "2026-10-16",
        mode: "IN_PERSON",
        rawLocation: "Meeting point to be announced",
      },
    ],
    registration: { kind: "unknown" },
    sourcePosted: "2026-10-12",
  },
  {
    id: "garden",
    title: "Saturday planting morning",
    organizer: "Campus Green Circle",
    format: "Volunteering",
    topic: "Sustainability",
    audience: "All students",
    description:
      "Help plant a new bed of native shrubs. Gloves and tools are provided; bring water and a hat.",
    occurrences: [
      {
        id: "garden-1",
        startDate: "2026-10-17",
        startTime: "09:00",
        endTime: "11:00",
        mode: "IN_PERSON",
        placeCode: "YG",
        rawLocation: "Yunnan Garden, by the pavilion",
      },
    ],
    registration: {
      kind: "required",
      status: "OPEN",
      closesDate: "2026-10-16",
    },
    sourcePosted: "2026-10-09",
  },
  {
    id: "build",
    title: "Build weekend: 24-hour student hackathon",
    organizer: "Hackers Guild",
    format: "Competition",
    topic: "Technology",
    audience: "All students",
    description:
      "Form a team of two to four and build anything in 24 hours. Meals are provided. Teams present to a panel on Sunday morning.",
    occurrences: [
      {
        id: "build-1",
        startDate: "2026-10-17",
        startTime: "10:00",
        endDate: "2026-10-18",
        endTime: "10:00",
        mode: "IN_PERSON",
        placeCode: "LHN",
        rawLocation: "The Arc, level 4 open space",
      },
    ],
    registration: {
      kind: "required",
      status: "OPEN",
      closesDate: "2026-10-14",
      closesTime: "23:59",
      note: "Register as a team of two to four.",
    },
    sourcePosted: "2026-10-01",
  },
  {
    id: "run",
    title: "Sunrise run around campus",
    organizer: "Running Club",
    format: "Sports session",
    topic: "Sports",
    audience: "All students",
    description:
      "An easy 5 km loop at conversation pace. Meet at the Sports Centre entrance.",
    occurrences: [
      {
        id: "run-1",
        startDate: "2026-10-18",
        startTime: "06:30",
        endTime: "07:30",
        mode: "IN_PERSON",
        placeCode: "SRC",
        rawLocation: "SRC main entrance",
      },
    ],
    registration: { kind: "not-needed" },
    sourcePosted: "2026-10-11",
  },
  {
    id: "breathe",
    title: "Mindful Monday: guided breathing",
    organizer: "Peer Wellbeing Network",
    format: "Workshop",
    topic: "Wellbeing",
    audience: "All students",
    description:
      "Thirty minutes of guided breathing to start the week. Mats are provided.",
    occurrences: [
      {
        id: "breathe-1",
        startDate: "2026-10-19",
        startTime: "12:30",
        endTime: "13:15",
        mode: "IN_PERSON",
        placeCode: "SSC",
        rawLocation: "Student Services Centre, wellness room",
      },
    ],
    registration: { kind: "unknown" },
    sourcePosted: "2026-10-12",
  },
  {
    id: "climb",
    title: "Intro to bouldering",
    organizer: "Climbing Club",
    format: "Sports session",
    topic: "Sports",
    audience: "All students",
    description:
      "Learn safe falling, basic footwork and how to read a route. Shoes are available in most sizes.",
    occurrences: [
      {
        id: "climb-1",
        startDate: "2026-10-12",
        startTime: "18:00",
        endTime: "20:00",
        mode: "IN_PERSON",
        placeCode: "SRC",
        rawLocation: "SRC climbing wall",
      },
    ],
    registration: {
      kind: "required",
      status: "CLOSED",
      closesDate: "2026-10-11",
    },
    sourcePosted: "2026-10-05",
  },
  {
    id: "pg-tea",
    title: "Welcome tea for new postgraduates",
    organizer: "Graduate Students' Association",
    format: "Social",
    topic: "Community",
    audience: "Postgraduates",
    description:
      "Meet other new research and coursework students over tea and snacks.",
    occurrences: [
      {
        id: "pg-tea-1",
        startDate: "2026-10-10",
        startTime: "15:00",
        endTime: "17:00",
        mode: "IN_PERSON",
        placeCode: "SSC",
        rawLocation: "Student Services Centre, level 2 lounge",
      },
    ],
    registration: { kind: "not-needed" },
    sourcePosted: "2026-10-03",
  },
];

export const SAMPLE_TODAY = "2026-10-13";

export const SAMPLE_TIMES = [
  { id: "morning", label: "9:10 am", minutes: 9 * 60 + 10 },
  { id: "afternoon", label: "3:40 pm", minutes: 15 * 60 + 40 },
  { id: "night", label: "10:30 pm", minutes: 22 * 60 + 30 },
] as const;

export type SampleTimeId = (typeof SAMPLE_TIMES)[number]["id"];
