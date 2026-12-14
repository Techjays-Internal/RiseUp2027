import "server-only";
import type { AnalystPorts } from "@analyst/context";
import { todayLocal } from "@server/config/env";
import { runPython } from "@server/integrations/sandbox/docker";
import { chatChartRepository as charts } from "@server/repositories/chat-chart.repository";
import { forecastRange } from "./forecast.service";
import { forecastAccuracy, recordForecast } from "./forecast-feedback.service";

export const analystPorts = (
    userId: string,
    sessionId: string,
): AnalystPorts => ({
    forecast: forecastRange,
    runPython,
    saveChart: (png) => charts.create(userId, sessionId, png),
    today: todayLocal,
    recordForecast: (file, result) =>
        recordForecast(userId, file.id, result, "chat"),
    accuracy: () => forecastAccuracy(userId),
});
