import { createSign } from "crypto";
import { svcConfigured, svcDb } from "./svcDb";

/**
 * GA4 데이터 API(2026-12-17). 관리자 화면이 GA 숫자를 직접 읽는다.
 *
 * 연결: 관리자 > GA 칸에 속성 ID(숫자)와 서비스 계정 JSON 키를 넣는다. 값은 admin_secret 표(sql/026, 서비스 키로만
 * 읽힘)에 두고, 브라우저에는 서비스 계정 이메일과 속성 ID 만 내려간다. 라이브러리 없이 JWT 를 직접 서명해 토큰을 받는다.
 */

export type GaCreds = { property: string; client_email: string; private_key: string };
export type GaPublic = { property: string; email: string } | null;

const SCOPE = "https://www.googleapis.com/auth/analytics.readonly";
const TOKEN_URL = "https://oauth2.googleapis.com/token";
const API = "https://analyticsdata.googleapis.com/v1beta";

/** 붙여 넣은 서비스 계정 JSON 과 속성 ID 를 검사해 저장할 모양으로. 틀리면 이유 문자열. */
export function parseCreds(property: string, json: string): GaCreds | string {
  const p = String(property ?? "").trim().replace(/^properties\//, "");
  if (!/^\d{5,15}$/.test(p)) return "속성 ID 는 숫자입니다(GA 관리 → 속성 설정 → 속성 ID). G- 로 시작하는 측정 ID 가 아닙니다.";
  let o: Record<string, unknown>;
  try { o = JSON.parse(String(json ?? "")); } catch { return "JSON 키 파일 내용 전체를 붙여 넣어 주세요."; }
  const email = String(o.client_email ?? "");
  const key = String(o.private_key ?? "");
  if (o.type !== "service_account" || !email.endsWith(".iam.gserviceaccount.com")) return "서비스 계정 키(JSON)가 아닙니다.";
  if (!key.includes("PRIVATE KEY")) return "JSON 안에 private_key 가 없습니다.";
  return { property: p, client_email: email, private_key: key };
}

export async function readCreds(): Promise<GaCreds | null> {
  if (!svcConfigured()) return null;
  const { data } = await svcDb().from("admin_secret").select("value").eq("key", "ga").maybeSingle();
  const v = (data?.value ?? null) as GaCreds | null;
  return v?.property && v.client_email && v.private_key ? v : null;
}

export async function readPublic(): Promise<GaPublic> {
  const c = await readCreds().catch(() => null);
  return c ? { property: c.property, email: c.client_email } : null;
}

export async function saveCreds(c: GaCreds) {
  const { error } = await svcDb().from("admin_secret")
    .upsert({ key: "ga", value: c, updated_at: new Date().toISOString() }, { onConflict: "key" });
  return error ? error.message : null;
}

export async function clearCreds() {
  const { error } = await svcDb().from("admin_secret").delete().eq("key", "ga");
  return error ? error.message : null;
}

const b64u = (s: string | Buffer) => Buffer.from(s).toString("base64").replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_");

let cached: { email: string; token: string; until: number } | null = null;

async function token(c: GaCreds): Promise<string> {
  if (cached && cached.email === c.client_email && cached.until > Date.now() + 60_000) return cached.token;
  const now = Math.floor(Date.now() / 1000);
  const head = b64u(JSON.stringify({ alg: "RS256", typ: "JWT" }));
  const body = b64u(JSON.stringify({ iss: c.client_email, scope: SCOPE, aud: TOKEN_URL, iat: now, exp: now + 3600 }));
  const sig = b64u(createSign("RSA-SHA256").update(`${head}.${body}`).sign(c.private_key));
  const r = await fetch(TOKEN_URL, {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer", assertion: `${head}.${body}.${sig}` }),
    cache: "no-store",
  });
  const j = (await r.json().catch(() => ({}))) as { access_token?: string; expires_in?: number; error_description?: string; error?: string };
  if (!r.ok || !j.access_token) throw new Error(`토큰을 받지 못했습니다: ${j.error_description || j.error || r.status}`);
  cached = { email: c.client_email, token: j.access_token, until: Date.now() + (j.expires_in ?? 3600) * 1000 };
  return j.access_token;
}

type Req = { dimensions?: string[]; metrics: string[]; limit?: number; orderBy?: "metric" | "dim"; filter?: { field: string; values: string[] } };
export type Row = { d: string[]; m: number[] };

function body(r: Req, days: number) {
  return {
    dateRanges: [{ startDate: `${days - 1}daysAgo`, endDate: "today" }],
    dimensions: (r.dimensions ?? []).map((name) => ({ name })),
    metrics: r.metrics.map((name) => ({ name })),
    limit: r.limit ?? 50,
    ...(r.orderBy === "dim" && r.dimensions?.length ? { orderBys: [{ dimension: { dimensionName: r.dimensions[0] } }] }
      : r.orderBy !== "dim" ? { orderBys: [{ metric: { metricName: r.metrics[0] }, desc: true }] } : {}),
    ...(r.filter ? { dimensionFilter: { filter: { fieldName: r.filter.field, inListFilter: { values: r.filter.values } } } } : {}),
  };
}

const rowsOf = (rep: { rows?: { dimensionValues?: { value: string }[]; metricValues?: { value: string }[] }[] }): Row[] =>
  (rep.rows ?? []).map((x) => ({ d: (x.dimensionValues ?? []).map((v) => v.value), m: (x.metricValues ?? []).map((v) => Number(v.value) || 0) }));

async function call<T>(c: GaCreds, path: string, payload: unknown): Promise<T> {
  const r = await fetch(`${API}/properties/${c.property}${path}`, {
    method: "POST",
    headers: { authorization: `Bearer ${await token(c)}`, "content-type": "application/json" },
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  const j = (await r.json().catch(() => ({}))) as T & { error?: { message?: string; status?: string } };
  if (!r.ok) {
    const msg = j.error?.message || String(r.status);
    if (j.error?.status === "PERMISSION_DENIED")
      throw new Error(`권한이 없습니다. GA 관리 → 속성 액세스 관리에 ${c.client_email} 을 '뷰어'로 추가했는지, Google Analytics Data API 를 켰는지 확인하세요. (${msg})`);
    throw new Error(msg);
  }
  return j;
}

/** 여러 보고서를 한 번에(batchRunReports 는 5개씩). */
export async function reports(c: GaCreds, days: number, reqs: Req[]): Promise<Row[][]> {
  const out: Row[][] = [];
  for (let i = 0; i < reqs.length; i += 5) {
    const part = reqs.slice(i, i + 5);
    const j = await call<{ reports?: Parameters<typeof rowsOf>[0][] }>(c, ":batchRunReports", { requests: part.map((r) => body(r, days)) });
    for (let k = 0; k < part.length; k++) out.push(rowsOf(j.reports?.[k] ?? {}));
  }
  return out;
}

/** 지금(최근 30분) 활성 사용자. */
export async function realtime(c: GaCreds): Promise<number> {
  const j = await call<Parameters<typeof rowsOf>[0]>(c, ":runRealtimeReport", { metrics: [{ name: "activeUsers" }] });
  return rowsOf(j)[0]?.m[0] ?? 0;
}
