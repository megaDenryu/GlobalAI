import { CodexAppServerClient } from "./app-server.mjs";
import { getCodexAvailability } from "./codex.mjs";

// 前提: Codex の app-server の thread/read は、会話の記録から番の最後の状態を返す。
// 追跡していたプロセスが消えたジョブの、番の終わり方を知るために使う。実行中の番を持つ実行器とは別の app-server を起動して読む。
const TURN_STATUS_KINDS = new Map([
  ["completed", "completed"],
  ["interrupted", "interrupted"],
  ["failed", "failed"],
  ["inProgress", "inProgress"]
]);

function findFinalAgentMessage(turn) {
  const messages = (turn.items ?? []).filter((item) => item?.type === "agentMessage" && typeof item.text === "string");
  const finalAnswer = messages.filter((item) => item.phase === "final_answer").at(-1);
  return (finalAnswer ?? messages.at(-1))?.text ?? "";
}

function describeTurn(turn) {
  return {
    kind: TURN_STATUS_KINDS.get(turn.status) ?? "unknown",
    status: turn.status ?? null,
    finalMessage: findFinalAgentMessage(turn),
    errorMessage: turn.error?.message ?? null,
    detail: `turn status ${turn.status ?? "不明"}`
  };
}

function unreadableOutcome(detail) {
  return { kind: "unknown", status: null, finalMessage: "", errorMessage: null, detail };
}

export async function readTurnOutcome(cwd, threadId, turnId) {
  const availability = getCodexAvailability(cwd);
  if (!availability.available) {
    return unreadableOutcome(`Codex CLI が使えない: ${availability.detail}`);
  }

  let client = null;
  try {
    client = await CodexAppServerClient.connect(cwd, { disableBroker: true });
    const response = await client.request("thread/read", { threadId, includeTurns: true });
    const turn = (response.thread?.turns ?? []).find((candidate) => candidate.id === turnId);
    if (!turn) {
      return unreadableOutcome(`会話 ${threadId} の記録に番 ${turnId} が無い`);
    }
    return describeTurn(turn);
  } catch (error) {
    return unreadableOutcome(`会話の記録を読めなかった: ${error instanceof Error ? error.message : String(error)}`);
  } finally {
    await client?.close().catch(() => {});
  }
}
