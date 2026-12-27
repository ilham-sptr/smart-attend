export const ACTIVITIES = [
  {
    key: "sitting",
    label: "Sitting",
    color: "#2dd4bf",
    description: "Posture label from the Phase 1 classifier",
  },
  {
    key: "standing",
    label: "Standing",
    color: "#fbbf24",
    description: "Posture label from the Phase 1 classifier",
  },
  {
    key: "moving",
    label: "Moving",
    color: "#c084fc",
    description: "Movement label after temporal smoothing",
  },
  {
    key: "unknown",
    label: "Unknown",
    color: "#94a3b8",
    description: "Pose or movement could not be classified confidently",
  },
];

export const ACTIVITY_BY_KEY = Object.fromEntries(
  ACTIVITIES.map((activity) => [activity.key, activity]),
);

export const SESSION_STATUS_LABELS = {
  active: "Live",
  stopped: "Stopped",
  error: "Error",
};

export const SESSION_PAGE_SIZE = 10;
export const PREVIEW_POLL_INTERVAL_MS = 240;
export const HEALTH_POLL_INTERVAL_MS = 5000;
export const CURRENT_POLL_INTERVAL_MS = 4000;
export const ANALYTICS_POLL_INTERVAL_MS = 5000;
