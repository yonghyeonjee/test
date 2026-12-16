import Anthropic from "@anthropic-ai/sdk";
import type { Role } from "./jobRole";
import type { JobSummary } from "./jobSummary";
import type { Job } from "./pubJobs";
import { svcDb } from "./svcDb";

/**
 * 기관·직무별 자기소개서 예시(2026-12-01). 표 cover_letter(sql/021, sql/022)에 "기관 + 직무"당 한 편.
 *
 * 채용 공고 상세의 "자기소개서 예시 보기"를 처음 누르면 Claude 가 그 기관의 누리집 등에서 설립 목적·비전·주요 사업을
 * 찾아 읽고(웹 검색), 그 공고의 담당 업무·자격 요건과 엮어 예시를 쓴다. 저장해 두고, 같은 기관의 같은 직무
 * 공고에서는 저장된 것을 그대로 보인다. 다른 기관이면 그 기관에 맞춰 새로 만든다.
 * 예시는 버튼을 눌러야 받아 오는 글이라 쪽 HTML 에 들어가지 않는다 — 검색엔진이 읽는 본문은 그대로다.
 */

export const COVER_MODEL = "claude-opus-5-5";
/** pending 이 이보다 오래면 만들다 멈춘 것으로 보고 다시 맡는다. failed 도 이만큼 지나야 다시 시도한다. */
export const STALE_MS = 6 * 60_000;
/** 하루에 새로 만드는 최대 편수(비용 상한). 서버는 한 대라 메모리에서 센다. */
const MAX_PER_DAY = 150;

export const coverConfigured = () => Boolean((process.env.ANTHROPIC_API_KEY ?? "").trim());

let day = "";
let made = 0;
/** 오늘(한국 날짜) 더 만들 수 있나. 맡을 때 하나 센다. */
export function takeDailySlot(): boolean {
  const today = new Date(Date.now() + 9 * 3_600_000).toISOString().slice(0, 10);
  if (today !== day) { day = today; made = 0; }
  if (made >= MAX_PER_DAY) return false;
  made += 1;
  return true;
}

export type CoverRow = {
  role_key: string; org: string; role_name: string; status: "pending" | "ready" | "failed";
  body: string | null; updated_at: string;
};

export async function readCover(roleKey: string, org: string): Promise<CoverRow | null> {
  const { data, error } = await svcDb().from("cover_letter")
    .select("role_key,org,role_name,status,body,updated_at").eq("role_key", roleKey).eq("org", org).maybeSingle();
  if (error) throw new Error(error.message);
  return (data as CoverRow | null) ?? null;
}

/**
 * 이 기관·직무를 만들 차례를 맡는다. 맡았으면 true — 그 요청이 만든다. 두 사람이 동시에 눌러도 하나만 맡는다:
 * 없으면 넣기(겹치면 무시), 있으면 "ready 가 아니고 오래된 것"만 고쳐 쓰기.
 */
export async function claimCover(role: Role, org: string, jobId: string, row: CoverRow | null): Promise<boolean> {
  const db = svcDb();
  const now = new Date().toISOString();
  if (!row) {
    const { data, error } = await db.from("cover_letter")
      .upsert({ role_key: role.key, org, job_id: jobId, role_name: role.name, status: "pending", updated_at: now },
              { onConflict: "role_key,org", ignoreDuplicates: true })
      .select("role_key");
    return !error && (data ?? []).length > 0;
  }
  if (row.status === "ready") return false;
  const stale = new Date(Date.now() - STALE_MS).toISOString();
  const { data, error } = await db.from("cover_letter")
    .update({ status: "pending", job_id: jobId, error: null, updated_at: now })
    .eq("role_key", role.key).eq("org", org).neq("status", "ready").lt("updated_at", stale)
    .select("role_key");
  return !error && (data ?? []).length > 0;
}

/** 맡았다가 만들지 못하게 된 것을 실패로 적는다(STALE_MS 뒤 다시 맡을 수 있다). */
export async function failCover(roleKey: string, org: string, msg: string) {
  await svcDb().from("cover_letter")
    .update({ status: "failed", error: msg.slice(0, 500), updated_at: new Date().toISOString() })
    .eq("role_key", roleKey).eq("org", org).then(() => {}, () => {});
}

const SYSTEM = `당신은 한국 공공기관(중앙부처·지자체·공공기관·학교) 채용에 지원하는 사람을 위해, 특정 기관의 특정 공고에 맞춘 자기소개서 "예시"를 쓰는 사람입니다.
읽는 사람은 이 예시로 구조와 말투, 그리고 "이 기관에 맞춰 쓴다는 것이 무엇인지"를 익힌 뒤 자기 경험으로 바꿔 씁니다.

먼저 웹 검색으로 이 기관을 알아봅니다.
- 찾을 것: 설립 목적이나 기관의 역할, 미션·비전·핵심가치(또는 지자체의 시정·군정 목표, 교육청의 교육 지표), 지금 하고 있는 주요 사업이나 최근 중점 과제, 이 직무가 일할 부서나 시설이 하는 일.
- 기관의 공식 누리집, 공공기관 경영정보 공개시스템(알리오), 정부·지자체 보도자료를 먼저 봅니다. 블로그·카페·취업 커뮤니티의 말은 사실 근거로 쓰지 않습니다.
- 찾은 사실만 씁니다. 찾지 못한 것은 지어내지 말고 [자리표시]로 남기거나 일반적인 말로 씁니다. 기관 이름이 흔하거나 같은 이름의 다른 기관이 있으면 공고의 지역과 기관 구분으로 맞는 곳인지 확인합니다.

그다음 자기소개서 예시를 씁니다.
- 지원 동기는 이 기관이 실제로 하는 일(찾은 사실)과 이 공고의 담당 업무를 구체적으로 잇습니다. "공공에 기여하고 싶어서" 같은 어느 기관에나 맞는 말로 끝내지 않습니다.
- 직무 역량과 경험 문항은 공고의 자격 요건·우대 사항·담당 업무에 맞춥니다.
- 블라인드 채용 원칙을 지킵니다. 출신 학교, 출신 지역, 가족 관계, 나이, 성별, 사진·신체 정보를 쓰지 않습니다.
- 지원자 개인의 사실(이전 근무처, 근무 기간, 숫자로 된 성과, 가진 자격증 이름 등)은 지어내지 않고 [대괄호 자리표시]로 둡니다. 예: [이전 근무처], [6개월], [담당한 프로그램 이름].
- 과장하지 않습니다. 공공 일자리 면접관이 보는 것은 성실함, 규정·절차 준수, 민원인과 동료를 대하는 태도, 직무와 기관에 대한 현실적인 이해입니다.
- 문항마다 500~700자, 존댓말 문어체("~습니다"). 각 문항은 구체적인 상황 하나를 중심으로 씁니다(상황 → 내가 한 일 → 결과 → 배운 점).

출력 형식(검색을 마친 뒤 이 형식으로만, 앞뒤 인사말이나 검색 과정 설명 없이):
■ 1. 지원 동기
(본문)

■ 2. 직무 관련 경험과 역량
(본문)

■ 3. 협업·갈등 해결 경험
(본문)

■ 4. 입사 후 포부
(본문)

▶ 이 기관에 맞춘 부분
- (예시에서 이 기관·공고에 맞춰 쓴 곳이 어디이고 무엇을 근거로 했는지, 세 줄 안팎)

▶ 이 예시를 내 것으로 바꿀 때
- (특히 바꿔 써야 할 곳이나 넣으면 좋은 경험, 세 줄 안팎)

▶ 참고한 곳
- (기관 정보를 확인한 페이지 제목과 주소. 한 줄에 하나. 찾지 못했으면 "기관 정보를 찾지 못해 직무 일반 내용으로 썼습니다")`;

function prompt(role: Role, job: Job, sum: JobSummary | null): string {
  const lines = [
    `기관: ${job.org ?? "(공고에 기관 이름 없음)"}`,
    job.hire ? `기관 구분: ${job.hire}` : "",
    job.region ? `근무 지역: ${job.region}` : "",
    `공고 제목: ${job.title}`,
    `직무: ${role.name}`,
    `이 직무가 보통 하는 일: ${role.does}`,
    `이 직무에 흔히 요구하거나 우대하는 것: ${role.needs.join(" / ")}`,
  ];
  if (sum) {
    if (sum.one_line) lines.push(`공고 요약: ${sum.one_line}`);
    const pos = sum.positions.map((p) => [p.name, p.grade, p.type, p.headcount && `${p.headcount}명`].filter(Boolean).join(" ")).filter(Boolean);
    if (pos.length) lines.push(`모집 분야: ${pos.join(" / ")}`);
    if (sum.requirements.length) lines.push(`자격 요건:\n${sum.requirements.map((x) => `- ${x}`).join("\n")}`);
    if (sum.preferred.length) lines.push(`우대 사항:\n${sum.preferred.map((x) => `- ${x}`).join("\n")}`);
    const w = [sum.work.place && `근무지 ${sum.work.place}`, sum.work.hours && `근무시간 ${sum.work.hours}`, sum.work.term && `계약 ${sum.work.term}`].filter(Boolean);
    if (w.length) lines.push(`근무 조건: ${w.join(", ")}`);
    if (sum.process.length) lines.push(`전형: ${sum.process.join(" → ")}`);
  }
  lines.push("", "이 기관의 이 공고에 지원하는 사람을 위한 자기소개서 예시를 써 주세요.");
  return lines.filter(Boolean).join("\n");
}

let client: Anthropic | null = null;

type CreateParams = Parameters<Anthropic["beta"]["messages"]["create"]>[0];
type Msg = CreateParams["messages"][number];

/** 만들어서 저장한다. 실패는 failed 로 적는다(STALE_MS 뒤 다시 누르면 다시 만든다). 기다리지 않고 불러도 된다. */
export async function generateCover(role: Role, job: Job, sum: JobSummary | null): Promise<void> {
  const db = svcDb();
  const org = job.org ?? "";
  try {
    client ??= new Anthropic();
    const messages: Msg[] = [{ role: "user", content: prompt(role, job, sum) }];
    let res;
    // 웹 검색이 길어지면 서버가 차례를 잠시 멈추고(pause_turn) 돌려준다. 받은 그대로 덧붙여 이어 가게 한다.
    for (let turn = 0; turn < 4; turn++) {
      res = await client.beta.messages.create({
        model: COVER_MODEL,
        max_tokens: 16000,
        // 거절되면 서버가 다른 모델로 한 번 더 돌린다(분류 범주에 맞춰 알아서 고른다).
        betas: ["server-side-fallback-2026-07-01"],
        fallbacks: "default",
        output_config: { effort: "medium" },
        tools: [{ type: "web_search_20260209", name: "web_search", max_uses: 6, user_location: { type: "approximate", country: "KR" } }],
        system: SYSTEM,
        messages,
      });
      if (res.stop_reason !== "pause_turn") break;
      // 응답 블록(BetaContentBlock)을 요청 블록 자리에 그대로 되돌려 보낸다 — 문서가 권하는 방식이라 형만 맞춘다.
      messages.push({ role: "assistant", content: res.content } as unknown as Msg);
    }
    if (!res) throw new Error("응답 없음");
    if (res.stop_reason === "refusal") throw new Error(`거절됨(${res.stop_details?.category ?? "분류 없음"})`);
    // 검색 전에 쓴 말("찾아보겠습니다")은 버리고 첫 문항부터.
    const all = res.content.flatMap((b) => (b.type === "text" ? [b.text] : [])).join("");
    const at = all.indexOf("■");
    if (at < 0) throw new Error(`형식이 맞지 않음(stop_reason ${res.stop_reason}, ${all.length}자)`);
    const body = all.slice(at).trim();
    const { error } = await db.from("cover_letter")
      .update({ status: "ready", body, model: res.model, error: null, updated_at: new Date().toISOString() })
      .eq("role_key", role.key).eq("org", org);
    if (error) throw new Error(`저장 실패: ${error.message}`);
  } catch (e) {
    const msg = e instanceof Error ? e.message : String(e);
    console.warn("[cover-letter]", role.key, org, msg);
    await failCover(role.key, org, msg);
  }
}
