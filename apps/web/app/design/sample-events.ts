// Fictional content for comparing designs, never canonical event data.
export type SampleEvent = {
  id: string;
  title: string;
  category: "Social" | "Sports" | "Creative" | "Learning" | "Community";
  host: string;
  place: string | null;
  location: string;
  date: number;
  time: string;
  startMinutes?: number;
  description: string;
  registration: string;
  symbol: string;
  tone: string;
  extraSession?: { date: number; time: string; startMinutes: number };
};

export const DEMO_TODAY = 13;
export const WEEK = [12, 13, 14, 15, 16, 17, 18] as const;
export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

// Prototype anchors copied from the reviewed venues/geography.json snapshot.
// The events are fictional; these points identify buildings, not their rooms.
export const SAMPLE_PLACES = [
  { name: "North Spine", longitude: 103.6808884, latitude: 1.3464429 },
  { name: "The Hive", longitude: 103.6827198, latitude: 1.3432334 },
  { name: "South Spine", longitude: 103.6814618, latitude: 1.343279 },
  { name: "Sports Centre", longitude: 103.688562, latitude: 1.3486226 },
] as const;

export const EVENTS: SampleEvent[] = [
  {
    id: "coffee",
    title: "Coffee, conversation & a little downtime",
    category: "Social",
    host: "Campus Coffee Club",
    place: "North Spine",
    location: "North Spine · café seating area",
    date: 13,
    time: "3–5 pm",
    startMinutes: 900,
    description:
      "A relaxed afternoon to meet someone new, swap stories, or simply take a break between classes. Come by on your own or bring a friend.",
    registration: "No registration needed in this sample",
    symbol: "☕",
    tone: "peach",
  },
  {
    id: "badminton",
    title: "An open court, a friendly game",
    category: "Sports",
    host: "Student Sports Circle",
    place: "Sports Centre",
    location: "Sports Centre · indoor courts",
    date: 13,
    time: "4–6 pm",
    startMinutes: 960,
    description:
      "Casual badminton for all levels. Bring a racket if you have one; the sample session includes a few to borrow. Pick a session that suits you.",
    registration: "Sign-up requested · sample registration",
    symbol: "↗",
    tone: "lime",
    extraSession: { date: 16, time: "4–6 pm", startMinutes: 960 },
  },
  {
    id: "clay",
    title: "Make your first clay cup",
    category: "Creative",
    host: "Student Makers",
    place: "The Hive",
    location: "The Hive · workshop room",
    date: 13,
    time: "5:30–7 pm",
    startMinutes: 1050,
    description:
      "An introduction to shaping clay by hand. No experience needed. Try a new material and spend an evening making something of your own.",
    registration: "Registration details not confirmed",
    symbol: "◒",
    tone: "lilac",
  },
  {
    id: "research",
    title: "AI for research, without the jargon",
    category: "Learning",
    host: "Research Skills Collective",
    place: "North Spine",
    location: "North Spine · LT2A",
    date: 14,
    time: "6–8 pm",
    startMinutes: 1080,
    description:
      "A practical conversation about using AI tools thoughtfully in research. Bring a question from your own work, whether you are just starting out or already exploring.",
    registration: "Register by Tue 13 Oct, 6 pm · sample deadline",
    symbol: "✳",
    tone: "blue",
  },
  {
    id: "cv",
    title: "A fresh pair of eyes on your CV",
    category: "Learning",
    host: "Student Career Circle",
    place: null,
    location: "Online · meeting link provided after sign-up",
    date: 14,
    time: "12–1 pm",
    startMinutes: 720,
    description:
      "A small online session to work on clarity and structure in your CV. You can join from wherever you are. This sample is intentionally discoverable without a physical map pin.",
    registration: "Sign-up requested · sample registration",
    symbol: "Aa",
    tone: "sand",
  },
  {
    id: "film",
    title: "A film night with good company",
    category: "Social",
    host: "Campus Film Circle",
    place: "South Spine",
    location: "South Spine · gathering room",
    date: 15,
    time: "7:30–9:30 pm",
    startMinutes: 1170,
    description:
      "An evening screening followed by an informal conversation. You do not need to be a film expert to join in. The screening title would come from the actual announcement.",
    registration: "No registration needed in this sample",
    symbol: "▶",
    tone: "pink",
  },
  {
    id: "photo",
    title: "Look at campus a little differently",
    category: "Creative",
    host: "Student Photography Circle",
    place: null,
    location: "Meeting place to be announced",
    date: 16,
    time: "Time to be announced",
    description:
      "A photography walk for phones and cameras alike. The sample announcement has a date but no confirmed time or meeting point, so the design keeps those gaps visible.",
    registration: "Registration details not confirmed",
    symbol: "◎",
    tone: "mint",
  },
  {
    id: "garden",
    title: "A slower Saturday in the garden",
    category: "Community",
    host: "Campus Green Circle",
    place: "The Hive",
    location: "The Hive · meet at the entrance",
    date: 17,
    time: "9–11 am",
    startMinutes: 540,
    description:
      "Meet at the Hive for a morning of planting and conversation. This fictional activity gives the concepts a community event alongside workshops, sport, and social gatherings.",
    registration: "Register by Fri 16 Oct · sample deadline",
    symbol: "❋",
    tone: "mint",
  },
];

export function sampleDate(date: number) {
  const weekday = DAYS[date - 12] ?? "";
  return `${weekday} ${date} Oct`;
}

export function eventOnDay(
  event: SampleEvent,
  day: number,
): SampleEvent | null {
  if (event.date === day) return event;
  if (event.extraSession?.date === day)
    return {
      ...event,
      date: day,
      time: event.extraSession.time,
      startMinutes: event.extraSession.startMinutes,
    };
  return null;
}

export function bySchedule(left: SampleEvent, right: SampleEvent) {
  return (
    left.date - right.date ||
    (left.startMinutes ?? Infinity) - (right.startMinutes ?? Infinity)
  );
}
