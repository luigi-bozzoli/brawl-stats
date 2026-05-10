const BASE_URL = "https://gp8kykxjw7.execute-api.eu-south-1.amazonaws.com";

export const endpoints = {
    globalStats: `${BASE_URL}/stats`,
    playerByTag: (playerId: string) => `${BASE_URL}/stats/${playerId}`
} as const;