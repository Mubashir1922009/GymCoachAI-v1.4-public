export const dashboardMode = {
  label: "Preview mode",
  description: "No profile connected",
};

// Used only on the public landing-page mock-up. It is sample marketing data,
// never a user's training history.
export const weeklyProgress = {
  workoutsCompleted: 3,
  workoutsPlanned: 4,
  trainingHours: 2.4,
  volumeChangePercent: 8,
};

// The dashboard must not imply personal history before a profile and real
// workout records exist.
export const emptyDashboardProgress = {
  workoutsCompleted: 0,
  workoutsPlanned: 0,
  trainingHours: 0,
};

export const previewWorkoutPlanSummary = [
  "Dashboard preview sample plan only; this is not saved personal workout data.",
  "Session: upper-body strength example, about 45 minutes.",
  "Exercise order: 1) dumbbell bench press, 3 sets of 8-10 reps;",
  "2) one-arm dumbbell row, 3 sets of 10 reps;",
  "3) seated shoulder press, 2 sets of 10-12 reps.",
  "Design intent: prioritise the dumbbell bench press, alternate a press with a pull,",
  "then finish with a secondary compound press. The seated shoulder press is a",
  "multi-joint exercise that still trains the shoulders and triceps; it is not an",
  "isolation movement.",
].join(" ");
