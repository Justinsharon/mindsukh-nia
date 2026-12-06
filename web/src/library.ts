/** Demo-only guided meditations from free, non-commercial libraries. Streamed straight from the source, never re-hosted
 *  or edited (UCLA's licence is NoDerivatives). Shown with credit + licence. Replace with MindSukh's own recordings
 *  before any paid pilot: these licences are NonCommercial. Toggle with DEMO_LIBRARY on the server. */
export type Ext = { id: string; title: string; mins: number; lang: "en" | "hi"; cover: string; src: string; credit: string; license: string; licenseUrl: string; sourceUrl: string };

const UCLA = { credit: "Diana Winston, UCLA Mindful · © The Regents of the University of California", license: "CC BY-NC-ND 4.0",
  licenseUrl: "https://creativecommons.org/licenses/by-nc-nd/4.0/", sourceUrl: "https://www.uclahealth.org/programs/uclamindful/free-guided-meditations/guided-meditations" };
const U = "https://d1cy5zxxhbcbkk.cloudfront.net/guided-meditations/";
const FMP = { license: "CC BY-NC-SA", licenseUrl: "https://creativecommons.org/licenses/by-nc-sa/4.0/", sourceUrl: "https://sites.google.com/a/freemindfulness.org/free-mindfulness/download" };
const D = (id: string) => `https://drive.google.com/uc?export=download&id=${id}`;

export const EXTERNAL: Ext[] = [
  { id: "UC-BREATH-EN", title: "Breathing meditation", mins: 5, lang: "en", cover: "worry", src: U + "01_Breathing_Meditation.mp3", ...UCLA },
  { id: "UC-BREATH-HI", title: "साँस पर ध्यान (Breathing)", mins: 5, lang: "hi", cover: "worry", src: U + "Hindi-breathing.mp3", ...UCLA },
  { id: "UC-SCAN-EN", title: "Short body scan", mins: 3, lang: "en", cover: "focus", src: U + "Body-Scan-Meditation.mp3", ...UCLA },
  { id: "UC-SCAN-HI", title: "छोटा बॉडी स्कैन (Body scan)", mins: 3, lang: "hi", cover: "focus", src: U + "Hindi-bodyscan.mp3", ...UCLA },
  { id: "UC-KIND-EN", title: "Loving kindness", mins: 9, lang: "en", cover: "sleep", src: U + "05_Loving_Kindness_Meditation.mp3", ...UCLA },
  { id: "UC-KIND-HI", title: "मैत्री ध्यान (Loving kindness)", mins: 9, lang: "hi", cover: "sleep", src: U + "Hindi-lovingKindness.mp3", ...UCLA },
  { id: "UC-HARD-EN", title: "Working with difficulties", mins: 7, lang: "en", cover: "worry", src: U + "04_Meditation_for_Working_with_Difficulties.mp3", ...UCLA },
  { id: "UC-HARD-HI", title: "मुश्किलों के साथ (Difficulties)", mins: 7, lang: "hi", cover: "worry", src: U + "Hindi-difficulties.mp3", ...UCLA },
  { id: "UC-SLEEP-EN", title: "Body scan for sleep", mins: 13, lang: "en", cover: "sleep", src: U + "Body-Scan-for-Sleep.mp3", ...UCLA },
  { id: "FM-3MIN-EN", title: "Three-minute breathing", mins: 4, lang: "en", cover: "worry", src: D("1nzkNZ9r2SWWn86NTDykEkCj4HosAgfGb"), credit: "Peter Morgan · Free Mindfulness Project", ...FMP },
  { id: "FM-SPACE-EN", title: "Three-step breathing space", mins: 4, lang: "en", cover: "focus", src: D("1ARGVWs6UMWAe8mTxExvTWVBurU65SDac"), credit: "Peter Morgan · Free Mindfulness Project", ...FMP },
  { id: "FM-TENSION-EN", title: "Tension release", mins: 6, lang: "en", cover: "walk", src: D("1dcsW9byG8G4Gyb1hFvtFS27LnrBdfvDA"), credit: "Vidyamala Burch, Breathworks · Free Mindfulness Project", ...FMP },
];
export const ext = (id: string) => EXTERNAL.find((e) => e.id === id);
