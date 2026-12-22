"use server";

import { revalidatePath } from "next/cache";
import { isLoggedIn } from "@/lib/auth";
import { clearCreds, parseCreds, readCreds, realtime, reports, saveCreds, type Row } from "@/lib/ga";

/** GA 연결·보고서(2026-12-17). 관리자 로그인만. 키는 서버에서만 다루고 화면에는 돌려주지 않는다. */

export async function gaSave(property: string, json: string): Promise<{ error: string | null }> {
  if (!isLoggedIn()) return { error: "로그인이 필요합니다." };
  const c = parseCreds(property, json);
  if (typeof c === "string") return { error: c };
  const err = await saveCreds(c);
  if (err) return { error: err };
  revalidatePath("/admin");
  return { error: null };
}

export async function gaClear(): Promise<{ error: string | null }> {
  if (!isLoggedIn()) return { error: "로그인이 필요합니다." };
  const err = await clearCreds();
  revalidatePath("/admin");
  return { error: err };
}

export type GaReport = {
  days: number;
  now: number | null;
  sum: { users: number; newUsers: number; sessions: number; views: number; engaged: number; avgSec: number };
  daily: Row[]; channel: Row[]; srcMed: Row[]; landing: Row[]; pages: Row[]; events: Row[]; device: Row[]; googleLanding: Row[]; region: Row[];
};

export async function gaReport(days: number): Promise<{ error: string | null; r: GaReport | null }> {
  if (!isLoggedIn()) return { error: "로그인이 필요합니다.", r: null };
  const d = [1, 7, 28, 90].includes(days) ? days : 7;
  const c = await readCreds().catch(() => null);
  if (!c) return { error: "아직 연결하지 않았습니다.", r: null };
  try {
    const [sum, daily, channel, srcMed, landing, pages, events, device, googleLanding, region] = await reports(c, d, [
      { metrics: ["activeUsers", "newUsers", "sessions", "screenPageViews", "engagementRate", "averageSessionDuration"] },
      { dimensions: ["date"], metrics: ["activeUsers", "sessions", "screenPageViews"], orderBy: "dim", limit: 100 },
      { dimensions: ["sessionDefaultChannelGroup"], metrics: ["sessions", "activeUsers", "engagementRate"], limit: 12 },
      { dimensions: ["sessionSourceMedium"], metrics: ["sessions", "activeUsers"], limit: 15 },
      { dimensions: ["landingPage"], metrics: ["sessions", "activeUsers", "engagementRate"], limit: 15 },
      { dimensions: ["pagePath"], metrics: ["screenPageViews", "activeUsers"], limit: 15 },
      { dimensions: ["eventName"], metrics: ["eventCount", "totalUsers"], limit: 30 },
      { dimensions: ["deviceCategory"], metrics: ["activeUsers", "sessions"], limit: 5 },
      { dimensions: ["landingPage"], metrics: ["sessions", "activeUsers"], limit: 15, filter: { field: "sessionSourceMedium", values: ["google / organic"] } },
      { dimensions: ["region"], metrics: ["activeUsers"], limit: 10 },
    ]);
    const s = sum[0]?.m ?? [];
    const now = await realtime(c).catch(() => null);
    return {
      error: null,
      r: {
        days: d, now,
        sum: { users: s[0] ?? 0, newUsers: s[1] ?? 0, sessions: s[2] ?? 0, views: s[3] ?? 0, engaged: s[4] ?? 0, avgSec: s[5] ?? 0 },
        daily, channel, srcMed, landing, pages, events, device, googleLanding, region,
      },
    };
  } catch (e) {
    return { error: e instanceof Error ? e.message : String(e), r: null };
  }
}
