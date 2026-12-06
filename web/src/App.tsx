import { BrowserRouter, Route, Routes } from "react-router-dom";
import { SignIn, Finish, Consent } from "./screens/Entry";
import { Call, Onboarding, Ready } from "./screens/Voice";
import { ComeBack, Home, Chat, Checkin, Tonight, Player, Library, Week } from "./screens/App2";
import { Summary, Match, Session, Plan, Goals, Profile } from "./screens/Care";
import { Queue, AlertView, PlanEditor, HR, CrisisTeam, Notes, Impact, People, Person, EarlySigns, Outcomes, Patterns, Research } from "./screens/Console";
import { Progress, Playbook, Support, FollowUp, Record, Measures, Exercises } from "./screens/Journey";

export default function App() {
  return <BrowserRouter><Routes>
    <Route path="/" element={<SignIn />} /><Route path="/finish" element={<Finish />} /><Route path="/consent" element={<Consent />} />
    <Route path="/onboarding" element={<Onboarding />} /><Route path="/ready" element={<Ready />} /><Route path="/home" element={<Home />} />
    <Route path="/call" element={<Call />} /><Route path="/chat" element={<Chat />} /><Route path="/checkin" element={<Checkin />} />
    <Route path="/tonight" element={<Tonight />} /><Route path="/play/:id" element={<Player />} /><Route path="/library" element={<Library />} />
    <Route path="/plan" element={<Plan />} /><Route path="/week" element={<Week />} /><Route path="/summary" element={<Summary />} /><Route path="/me" element={<Profile />} /><Route path="/match" element={<Match />} /><Route path="/session" element={<Session />} /><Route path="/goals" element={<Goals />} />
    <Route path="/console" element={<Queue />} /><Route path="/console/alert/:id" element={<AlertView />} /><Route path="/console/plan/:uid" element={<PlanEditor />} />
    <Route path="/hr" element={<HR />} /><Route path="/hr/impact" element={<Impact />} /><Route path="/console/notes" element={<Notes />} /><Route path="/console/people" element={<People />} /><Route path="/console/person/:uid" element={<Person />} /><Route path="/crisis" element={<CrisisTeam />} /><Route path="/comeback" element={<ComeBack />} />
    <Route path="/progress" element={<Progress />} /><Route path="/playbook" element={<Playbook />} /><Route path="/support" element={<Support />} /><Route path="/followup" element={<FollowUp />} /><Route path="/record" element={<Record />} /><Route path="/measures" element={<Measures />} /><Route path="/exercises" element={<Exercises />} />
    <Route path="/console/signs" element={<EarlySigns />} /><Route path="/console/outcomes" element={<Outcomes />} /><Route path="/hr/patterns" element={<Patterns />} /><Route path="/console/research" element={<Research />} />
  </Routes></BrowserRouter>;
}
