import Anthropic from "@anthropic-ai/sdk";
import type { Role } from "./jobRole";
import { svcDb } from "./svcDb";

/**
 * 직무별 자기소개서 예시(2026-12-01). 표 cover_letter(sql/021)에 직무 하나당 한 편.
 *
 * 채용 공고 상세의 "자기소개서 예시 보기"를 처음 누르면 Claude 로 만들어 저장하고, 같은 직무의 다른 공고에서는
 * 저장된 것을 그대로 보인다. 직무는 lib/jobRole 의 29가지뿐이라 만드는 횟수도 그만큼이다.
 * 예시는 버튼을 눌러야 받아 오는 글이라 쪽 HTML 에 들어가지 않는다 — 검색엔진이 읽는 본문은 그대로다.
 */

export const COVER_MODEL = "claude-opus-5-5";
/** pending 이 이보다 오래면 만들다 멈춘 것으로 보고 다시 맡는다. failed 도 이만큼 지나야 다시 시도한다. */
export const STALE_MS = 3 * 60_000;

export const coverConfigured = () => Boolean((process.env.ANTHROPIC_API_KEY ?? "").trim());

export type CoverRow = {
  role_key: string; role_name: string; status: "pending" | "ready" | "failed";
  body: string | null; updated_at: string;
};

export async function readCover(key: string): Promise<CoverRow | null> {
  const { data, error } = await svcDb().from("cover_letter")
    .select("role_key,role_name,status,body,updated_at").eq("role_key", key).maybeSingle();
  if (error) throw new Error(error.message);
  return (data as CoverRow | null) ?? null;
}

/**
 * 이 직무를 만들 차례를 맡는다. 맡았으면 true — 그 요청이 만든다. 두 사람이 동시에 눌러도 하나만 맡는다:
 * 없으면 넣기(겹치면 무시), 있으면 "ready 가 아니고 오래된 것"만 고쳐 쓰기.
 */
export async function claimCover(role: Role, row: CoverRow | null): Promise<boolean> {
  const db = svcDb();
  const now = new Date().toISOString();
  if (!row) {
    const { data, error } = await db.from("cover_letter")
      .upsert({ role_key: role.key, role_name: role.name, status: "pending", updated_at: now },
              { onConflict: "role_key", ignoreDuplicates: true })
      .select("role_key");
    return !error && (data ?? []).length > 0;
  }
  if (row.status === "ready") return false;
  const stale = new Date(Date.now() - STALE_MS).toISOString();
  const { data, error } = await db.from("cover_letter")
    .update({ status: "pending", error: null, updated_at: now })
    .eq("role_key", role.key).neq("status", "ready").lt("updated_at", stale)
    .select("role_key");
  return !error && (data ?? []).length > 0;
}

const SYSTEM = `당신은 한국 공공기관(중앙부처·지자체·공공기관·학교) 채용에 지원하는 사람을 위해 자기소개서 "예시"를 쓰는 사람입니다.
읽는 사람은 이 예시를 보고 구조와 말투를 익힌 뒤 자기 경험으로 바꿔 씁니다. 그러니:

- 블라인드 채용 원칙을 지킵니다. 출신 학교, 출신 지역, 가족 관계, 나이, 성별, 사진·신체 정보를 쓰지 않습니다.
- 지원자 개인의 사실(기관 이름, 근무 기간, 숫자로 된 성과, 자격증 이름 등)은 지어내지 않고 [대괄호 안 자리표시]로 둡니다. 예: [이전 근무처], [6개월], [담당한 프로그램 이름].
- 특정 기관 이름을 쓰지 않습니다. 같은 직무의 여러 공고에 함께 보이는 예시입니다.
- 과장하지 않습니다. 공공 일자리 면접관이 보는 것은 성실함, 규정·절차 준수, 민원인과 동료를 대하는 태도, 직무에 대한 현실적인 이해입니다.
- 문항은 공공기관 자기소개서에서 가장 흔한 네 가지로 씁니다: 지원 동기 / 직무 관련 경험과 역량 / 협업·갈등 해결 경험 / 입사 후 포부.
- 문항마다 500자 안팎, 존댓말 문어체("~습니다"). 각 문항은 구체적인 상황 하나를 중심으로 씁니다(상황 → 내가 한 일 → 결과 → 배운 점).

출력 형식(이 형식만, 앞뒤 인사말 없이):
■ 1. 지원 동기
(본문)

■ 2. 직무 관련 경험과 역량
(본문)

■ 3. 협업·갈등 해결 경험
(본문)

■ 4. 입사 후 포부
(본문)

▶ 이 예시를 내 것으로 바꿀 때
- (이 직무에서 특히 바꿔 써야 할 곳이나 넣으면 좋은 경험을 세 줄 안팎으로)`;

function prompt(role: Role): string {
  return [
    `직무: ${role.name}`,
    `이 직무가 보통 하는 일: ${role.does}`,
    `흔히 요구하거나 우대하는 것:\n${role.needs.map((n) => `- ${n}`).join("\n")}`,
    role.licenses?.length ? `관련 자격증: ${role.licenses.join(", ")}` : "",
    "",
    "이 직무에 지원하는 사람을 위한 자기소개서 예시를 써 주세요.",
  ].filter(Boolean).join("\n");
}

let client: Anthropic | null = null;

/** 만들어서 저장한다. 실패는 failed 로 적는다(STALE_MS 뒤 다시 누르면 다시 만든다). 기다리지 않고 불러도 된다. */
export async function generateCover(role: Role): Promise<void> {
  const db = svcDb();
  try {
    client ??= new Anthropic();
    const res = await client.beta.messages.create({
      model: COVER_MODEL,
      max_tokens: 16000,
      // 거절되면 서버가 다른 모델로 한 번 더 돌린다(분류 범주에 맞춰 알아서 고른다).
      betas: ["server-side-fallback-2026-07-01"],
      fallbacks: "default",
      output_config: { effort: "medium" },
      system: SYSTEM,
      messages: [{ role: "user", content: prompt(role) }],
    });
    if (res.stop_reason === "refusal") throw new Error(`거절됨(${res.stop_details?.category ?? "분류 없음"})`);
    const body = res.content.flatMap((b) => (b.type === "text" ? [b.text] : [])).join("\n").trim();
    if (!body.includes("■")) throw new Error(`형식이 맞지 않음(stop_reason ${res.stop_reason}, ${body.length}자)`);
    const { error } = await db.from("cover_letter")
      .update({ status: "ready", body, model: res.model, error: null, updated_at: new Date().toISOString() })
      .eq("role_key", role.key);
    if (error) throw new Error(`저장 실패: ${error.message}`);
  } catch (e) {
    const msg = e instanceof Error ? e.message : String(e);
    console.warn("[cover-letter]", role.key, msg);
    await db.from("cover_letter")
      .update({ status: "failed", error: msg.slice(0, 500), updated_at: new Date().toISOString() })
      .eq("role_key", role.key).then(() => {}, () => {});
  }
}
