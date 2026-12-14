// Types for the whole API contract (docs/PLAN.md §4).

export type Me = {
  id: number;
  email: string;
  nickname: string;
  is_staff: boolean;
  has_consented: boolean;
};

export type AuthConfig = {
  google_client_id: string | null;
  dev_login_enabled: boolean;
  invite_required: boolean;
};

export type AnalyticsEvent = "app_open" | "challenge_view" | "reveal_view" | "rules_view";

export type ChallengeStatus = "draft" | "selection" | "voting" | "revealed";
export type Origin = "ai" | "real";
export type VoteDecision = "accept" | "reject";
export type ItemDecision = "pending" | "accepted" | "rejected" | "no_majority";

export type Submission = { content_id: number; image_url: string; submitted_at: string };

export type TodayChallenge = {
  id: number;
  date: string;
  title: string;
  status: ChallengeStatus;
  selection_starts_at: string | null;
  selection_ends_at: string | null;
  voting_ends_at: string | null;
};

export type StepKey =
  | "no_challenge"
  | "upcoming"
  | "select"
  | "wait_voting"
  | "jury"
  | "wait_results"
  | "results"
  | "admin";
export type TodayStep = { key: StepKey; deadline: string | null };
export type NextChallenge = { date: string; title: string; selection_starts_at: string | null };

export type LeaderboardTopEntry = { rank: number; nickname: string; points: number; is_me: boolean };

export type Today = {
  challenge: TodayChallenge | null;
  my_submission: Submission | null;
  is_juror: boolean;
  jury_progress: { voted: number; total: number } | null;
  tasks: { key: "select" | "jury"; label: string; done: boolean }[];
  total_points: number;
  rank: number | null;
  leaderboard_top: LeaderboardTopEntry[];
  last_revealed_challenge_id: number | null;
  step: TodayStep;
  next_challenge: NextChallenge | null;
};

export type ChallengeOption = { id: number; image_url: string };

export type JuryItemView = { item_id: number; image_url: string; my_vote: VoteDecision | null };
export type Jury = { items: JuryItemView[]; voted: number; total: number };

export type RevealItem = {
  item_id: number;
  image_url: string;
  origin: Origin;
  decision: ItemDecision;
  accept_count: number;
  reject_count: number;
  my_vote: VoteDecision | null;
  my_vote_correct: boolean | null;
  i_submitted: boolean;
  submitted_by_count: number;
};
export type Reveal = {
  challenge: { id: number; date: string; title: string };
  items: RevealItem[];
  my_points: { player: number; juror: number; total: number };
};

export type HistoryEntry = { id: number; date: string; title: string; my_points: number };

export type LeaderboardEntry = {
  rank: number;
  nickname: string;
  points: number;
  challenges_played: number;
  jury_accuracy: number | null;
  fooled_count: number;
  is_me: boolean;
};

export type MyScore = {
  total_points: number;
  rank: number | null;
  challenges_played: number;
  jury_accuracy: number | null;
  fooled_count: number;
};

// ---- Backoffice ----
export type BoContent = {
  id: number;
  image_url: string;
  origin: Origin;
  title: string;
  category: string;
  is_removed: boolean;
  created_at: string;
  used_in_count: number;
};
export type BoContentUpload = { image: File; origin: Origin; title: string; category: string };
export type BoContentUpdate = { title: string; category: string; origin: Origin };

export type BoUser = {
  id: number;
  nickname: string;
  email: string;
  is_staff: boolean;
  is_active: boolean;
  date_joined: string;
  last_seen_at: string | null;
};
export type BoUserStats = { points: number; challenges_played: number };

export type BoReport = {
  id: number;
  content_id?: number;
  content_image_url?: string;
  user_nickname?: string;
  challenge_id?: number | null;
  created_at?: string;
  image_url?: string;
  reason: string;
  status: "open" | "resolved";
  [key: string]: unknown;
};

export type BoDashboard = {
  users_total: number;
  users_active_7d: number;
  challenge: null | {
    id: number;
    title: string;
    status: ChallengeStatus;
    submissions: number;
    votes: number;
    jurors_done: number;
    jurors_total: number;
  };
  upcoming: BoUpcomingDay[];
};
export type BoUpcomingDay = {
  date: string;
  challenge_id: number | null;
  title: string | null;
  status: ChallengeStatus | null;
};

export type BoChallengeRow = {
  id: number;
  date: string;
  title: string;
  status: ChallengeStatus;
  submissions: number;
  jurors: number;
  votes: number;
};

export type BoChallengeDetail = {
  id: number;
  date: string;
  title: string;
  status: ChallengeStatus;
  selection_starts_at: string | null;
  selection_ends_at: string | null;
  voting_ends_at: string | null;
  jury_size: number | null;
  ai_option_ids: number[];
  real_content_ids: number[];
  submissions: number;
  jurors: { nickname: string; voted: number; total: number }[];
  items: unknown[]; // shape owned by backend agent B
  [key: string]: unknown;
};

export type BoChallengeInput = {
  date: string;
  title: string;
  ai_option_ids: number[];
  real_content_ids: number[];
  selection_starts_at: string | null;
  selection_ends_at: string | null;
  voting_ends_at: string | null;
  jury_size: number | null;
};

export type BoAccuracyDay = {
  date: string;
  votes: number;
  jury_accuracy: number | null;
  picks: number;
  fooled_share: number | null;
};
export type BoLearning = {
  first_day_accuracy: number | null;
  last_day_accuracy: number | null;
  users_improved: number;
  users_compared: number;
};
export type BoContentAccuracy = {
  content_id: number;
  image_url: string;
  origin: Origin;
  votes: number;
  correct_share: number | null;
  decision_correct_count: number;
  rounds: number;
};

export type BoAnalytics = {
  accuracy_by_day?: BoAccuracyDay[];
  learning?: BoLearning | null;
  content_accuracy?: BoContentAccuracy[];
  participation_by_day: { date: string; active_users: number; submissions: number; votes: number }[];
  detection_accuracy: { overall: number | null; ai: number | null; real: number | null };
  juror_agreement: number | null;
  items: { correct: number; incorrect: number; no_majority: number };
  user_accuracy: { pseudonym: string; votes: number; accuracy: number | null }[];
  most_fooling: {
    content_id: number;
    image_url: string;
    origin: Origin;
    fooled_share: number | null;
    votes: number;
  }[];
};

export type ExportTable = "votes" | "submissions" | "events" | "scores";
