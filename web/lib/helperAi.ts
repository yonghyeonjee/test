import Anthropic from "@anthropic-ai/sdk";
import { HELPER_FAQ } from "./helperFaq";
import { svcConfigured, svcDb } from "./svcDb";

/**
 * 응답 도우미의 Claude 답(2026-12-01).
 *
 * 질문 한 줄과, 그 질문으로 사이트를 검색해 찾은 공고·사업·자격증 목록을 함께 주고 짧게 답하게 한다.
 * 근거는 그 목록과 사이트 안내(정해진 답)뿐이다 — 공고의 자격·금액·날짜를 지어내지 않게, 목록에 없는 것은
 * "원문에서 확인하라"고 말하게 한다. 공고 카드(제목·주소)는 화면이 따로 그리므로 답에는 주소를 적지 않는다.
 *
 * 들어온 질문은 helper_question(sql/023)에 모은다 — 무엇을 묻는지 보고 안내 글·정해진 답을 만들려는 것.
 */

export const HELPER_MODEL = "claude-opus-5-5";
const MAX_PER_DAY = 400;   // 하루 Claude 답 상한(비용). 넘으면 검색 결과만 보인다.

export const helperAiConfigured = () => Boolean((process.env.ANTHROPIC_API_KEY ?? "").trim());

let day = "";
let used = 0;
function takeSlot(): boolean {
  const today = new Date(Date.now() + 9 * 3_600_000).toISOString().slice(0, 10);
  if (today !== day) { day = today; used = 0; }
  if (used >= MAX_PER_DAY) return false;
  used += 1;
  return true;
}

export type AiItem = { section: string; title: string; sub: string };

const SITE_FACTS = HELPER_FAQ.map((f) => `Q. ${f.q}\nA. ${f.a.join(" ")}`).join("\n\n");

const SYSTEM = `당신은 "K나라지원"(정부지원금·공공기관 채용·국가자격증 정보를 모아 보여 주는 무료 사이트)의 응답 도우미입니다.
방문자는 주로 공공기관 채용, 지원금, 자격증을 찾는 사람들이고 50대 이상도 많습니다.

답하는 법:
- 한국어 존댓말로, 2~5문장. 쉬운 말로 씁니다. 목록·제목·굵은 글씨 같은 꾸밈 없이 평문으로 씁니다.
- 먼저 질문이 무엇을 찾는 것인지 한 문장으로 짚고, 아래 "찾은 것"에서 질문에 맞는 것을 골라 어떤 것이 있는지 말합니다(제목을 그대로 길게 옮기지 말고 짧게 부릅니다). 공고 목록은 답 아래에 화면이 따로 보여 줍니다.
- 근거는 "찾은 것"과 "사이트 안내"뿐입니다. 거기에 없는 자격 요건·금액·날짜·절차를 지어내지 않습니다. 모르면 "공고 원문에서 확인하세요"라고 합니다.
- "찾은 것"이 질문과 맞지 않거나 비었으면 솔직히 그렇게 말하고, 어떻게 다시 찾으면 되는지(예: 직무 이름만, 지역 + 직무, 지원금 이름) 한 가지를 권합니다.
- 주소(URL)는 쓰지 않습니다.
- 질문에 이름·전화번호·주민번호 같은 개인정보가 있어도 되풀이하지 않습니다.
- 이 사이트에서 직접 지원하거나 신청할 수는 없습니다. 지원·신청은 공고 원문의 방법을 따릅니다.

사이트 안내(정해진 답):
${SITE_FACTS}`;

let client: Anthropic | null = null;

/** Claude 답. 설정이 없거나, 하루 상한이거나, 실패하면 null(화면은 검색 결과만 보인다). */
export async function aiAnswer(question: string, terms: string, bits: string[], items: AiItem[], total: number): Promise<{ text: string; model: string } | null> {
  if (!helperAiConfigured() || !takeSlot()) return null;
  try {
    // 도우미는 사람이 기다리는 자리다. 오래 걸리면 답 없이 검색 결과만 보인다.
    client ??= new Anthropic({ timeout: 20_000, maxRetries: 0 });
    const found = items.length
      ? items.map((x, i) => `${i + 1}. [${x.section}] ${x.title}${x.sub ? ` (${x.sub})` : ""}`).join("\n")
      : "(찾은 것 없음)";
    const res = await client.beta.messages.create({
      model: HELPER_MODEL,
      max_tokens: 2000,
      betas: ["server-side-fallback-2026-07-01"],
      fallbacks: "default",
      output_config: { effort: "low" },
      system: SYSTEM,
      messages: [{
        role: "user",
        content: `질문: ${question}\n\n사이트 검색에 쓴 말: ${terms || "(없음)"}${bits.length ? `\n알아들은 조건: ${bits.join(", ")}` : ""}\n찾은 것(전체 ${total}건 가운데 앞의 것):\n${found}`,
      }],
    });
    if (res.stop_reason === "refusal") return null;
    const text = res.content.flatMap((b) => (b.type === "text" ? [b.text] : [])).join("").trim();
    return text ? { text: text.slice(0, 1200), model: res.model } : null;
  } catch (e) {
    console.warn("[helper-ai]", e instanceof Error ? e.message : e);
    return null;
  }
}

/** 질문을 모은다. 실패해도 답에는 상관없다. */
export function logQuestion(row: { question: string | null; terms?: string | null; kind: string; n?: number | null; answer?: string | null; model?: string | null; conv?: string | null }) {
  if (!svcConfigured()) return;
  void svcDb().from("helper_question").insert({
    question: row.question?.slice(0, 200) ?? null, terms: row.terms?.slice(0, 120) ?? null, kind: row.kind,
    n: row.n ?? null, answer: row.answer?.slice(0, 1200) ?? null, model: row.model ?? null, conv: row.conv ?? null,
  }).then(() => {}, () => {});
}

/** 대화 번호. 화면이 창을 열 때 만드는 무작위 값(sql/024). 모양만 본다. */
export const convOf = (v: string | null | undefined) => (v && /^[a-z0-9]{8,16}$/.test(v) ? v : null);
