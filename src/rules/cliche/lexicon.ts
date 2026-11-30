// Cliché & buzzword lexicon. Add phrases freely: one line each, optional `better` hint.
// Matching is case-insensitive on whole words; hyphens and spaces are interchangeable.
// `weight`: 1 = classic cliché, 0.5 = weak intensifier that only matters in bulk.

export interface ClicheEntry { phrase: string; better?: string; weight?: number }
export interface ClicheGroup { id: string; label: string; entries: ClicheEntry[] }

const e = (phrase: string, better?: string, weight = 1): ClicheEntry => ({ phrase, better, weight });

export const CLICHE_GROUPS: ClicheGroup[] = [
  {
    id: "photo",
    label: "Photography & film clichés",
    entries: [
      e("capturing moments", "name the actual moment you caught"),
      e("capture the moment", "say what happened in the frame"),
      e("capturing memories"), e("capture memories"), e("freeze time"), e("frozen in time"),
      e("timeless", "say what will still feel true in 20 years"),
      e("candid moments"), e("tell your story", "say whose story and what it was"),
      e("telling stories"), e("visual storytelling"), e("visual storyteller"), e("storyteller at heart"),
      e("through my lens"), e("through the lens"), e("behind the lens"),
      e("passionate about photography", "show the passion through a specific detail"),
      e("passion for photography"), e("passion for film"), e("eye for detail"), e("keen eye"),
      e("worth a thousand words"), e("every picture tells a story"), e("every frame tells a story"),
      e("chasing light"), e("light chaser"), e("painting with light"), e("paint with light"),
      e("golden hour magic"), e("cinematic experience"), e("cinematic masterpiece"),
      e("moments that matter"), e("moments that last forever"), e("memories that last a lifetime"),
      e("memories to cherish"), e("cherish forever"), e("relive the moment"), e("lifelong memories"),
      e("beauty in the ordinary"), e("beauty in everyday"), e("art of seeing"),
      e("raw and real"), e("authentic moments"), e("real moments"), e("genuine emotions"),
      e("pure emotion"), e("emotions come alive"), e("bring your vision to life"),
      e("bring stories to life"), e("brings it to life"), e("come to life"), e("comes to life"),
      e("a feast for the eyes"), e("eye candy"), e("visual treat"), e("visual journey"),
    ],
  },
  {
    id: "wedding",
    label: "Wedding clichés",
    entries: [
      e("happily ever after"), e("fairytale wedding"), e("fairy tale"), e("fairytale"),
      e("dream wedding"), e("big day", "use the date, place or a detail instead"), e("special day"),
      e("magical day"), e("once in a lifetime"), e("tie the knot"), e("tied the knot"), e("two souls"),
      e("soulmates"), e("soul mates"), e("love story", "describe this couple's specific story"),
      e("match made in heaven"), e("made for each other"), e("forever and always"),
      e("love is in the air"), e("a day to remember"), e("day to remember"), e("picture perfect"),
      e("perfect day"), e("love birds"), e("lovebirds"), e("journey of love"), e("began their journey"),
    ],
  },
  {
    id: "hype",
    label: "Hype & marketing buzzwords",
    entries: [
      e("world-class"), e("best-in-class"), e("cutting-edge"), e("state-of-the-art"), e("next level"),
      e("take it to the next level"), e("game changer"), e("game-changing"), e("unparalleled"),
      e("unmatched"), e("second to none"), e("top-notch"), e("high-quality", "show the quality instead of claiming it"),
      e("premium quality"), e("stunning", "say what makes it striking", 0.5),
      e("breathtaking", undefined, 0.5), e("jaw-dropping"), e("mind-blowing"), e("epic", undefined, 0.5),
      e("awesome", undefined, 0.5), e("amazing", undefined, 0.5), e("incredible", undefined, 0.5),
      e("unforgettable", undefined, 0.5), e("one-of-a-kind"), e("unique", undefined, 0.5), e("bespoke", undefined, 0.5),
      e("tailor-made"), e("seamless"), e("seamlessly"), e("elevate", undefined, 0.5), e("elevated", undefined, 0.5),
      e("innovative"), e("passionate", "replace with evidence of the passion", 0.5), e("dedicated team"),
      e("creative solutions"), e("exceeded expectations"), e("exceed expectations"), e("exceeded all expectations"),
      e("attention to detail", "show one detail you paid attention to"), e("above and beyond"),
      e("look no further"), e("dream come true"), e("the rest is history"), e("needs no introduction"),
    ],
  },
  {
    id: "travel",
    label: "Travel clichés",
    entries: [
      e("hidden gem"), e("off the beaten path"), e("off the beaten track"), e("wanderlust"),
      e("breathtaking views"), e("picturesque"), e("paradise on earth"), e("heaven on earth"),
      e("land of contrasts"), e("bucket list"), e("journey of a lifetime"), e("trip of a lifetime"),
      e("nestled", undefined, 0.5), e("best kept secret"), e("best-kept secret"), e("explore the unknown"),
      e("where the magic happens"), e("soak in the"), e("take your breath away"), e("took my breath away"),
      e("lost in the beauty"), e("mother nature"), e("postcard-perfect"), e("crystal clear waters"),
    ],
  },
  {
    id: "corporate",
    label: "Corporate & agency jargon",
    entries: [
      e("brand narrative"), e("content that converts"), e("engage your audience"), e("drive engagement"),
      e("scroll-stopping"), e("thumb-stopping"), e("value-add"), e("deliverables"), e("end-to-end"),
      e("360-degree"), e("holistic"), e("robust"), e("impactful"), e("best practices"), e("move the needle"),
      e("synergy"), e("leverage"), e("touch base"), e("circle back"), e("solutions-driven"), e("results-driven"),
      e("one-stop shop"), e("full-service"),
    ],
  },
  {
    id: "filler",
    label: "Filler & empty phrases",
    entries: [
      e("in today's world"), e("in this day and age"), e("at the end of the day"), e("needless to say"),
      e("it goes without saying"), e("without further ado"), e("last but not least"), e("each and every"),
      e("first and foremost"), e("very unique"), e("truly", undefined, 0.5), e("literally", undefined, 0.5),
      e("really", undefined, 0.5), e("very", undefined, 0.5), e("basically", undefined, 0.5),
      e("absolutely", undefined, 0.5), e("simply put"), e("all in all"), e("in a nutshell"),
      e("words cannot describe"), e("words can't describe"), e("no words"), e("speaks for itself"),
    ],
  },
];

const norm = (s: string) => s.toLowerCase().replace(/[’']/g, "'").replace(/[-‐–]/g, " ").replace(/\s+/g, " ");

export interface ClicheHit { group: string; groupLabel: string; phrase: string; count: number; weight: number; better?: string }

export function findCliches(text: string): ClicheHit[] {
  const hay = ` ${norm(text).replace(/[^a-z0-9' ]/g, " ").replace(/\s+/g, " ")} `;
  const hits: ClicheHit[] = [];
  for (const g of CLICHE_GROUPS) {
    for (const en of g.entries) {
      const needle = ` ${norm(en.phrase)} `;
      let count = 0;
      for (let i = hay.indexOf(needle); i !== -1; i = hay.indexOf(needle, i + 1)) count++;
      if (count) hits.push({ group: g.id, groupLabel: g.label, phrase: en.phrase, count, weight: en.weight ?? 1, better: en.better });
    }
  }
  // Drop a phrase if a longer phrase containing it also matched ("fairy tale" inside "fairytale wedding" etc.).
  return hits.filter((h) => !hits.some((o) => o !== h && o.phrase.length > h.phrase.length && norm(o.phrase).includes(norm(h.phrase))));
}

export const lexiconSize = () => CLICHE_GROUPS.reduce((n, g) => n + g.entries.length, 0);
