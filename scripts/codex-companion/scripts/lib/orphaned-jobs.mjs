import { isProcessAlive } from "./process.mjs";
import { listJobs, upsertJob, writeJobFile } from "./state.mjs";
import { readStoredJob } from "./job-control.mjs";
import { readTurnOutcome } from "./thread-outcome.mjs";
import { appendLogLine, nowIso } from "./tracked-jobs.mjs";
import { resolveWorkspaceRoot } from "./workspace.mjs";

// 実行器の起動の直後は、pid の記録が済む前の短い間がある。この間のジョブは、プロセスが無いと見なさない。
const PID_RECORDING_GRACE_MS = 60 * 1000;

function isActiveJob(job) {
  return job.status === "queued" || job.status === "running";
}

function isOrphaned(job) {
  if (!isActiveJob(job) || isProcessAlive(job.pid)) {
    return false;
  }
  if (Number.isInteger(job.pid)) {
    return true;
  }
  return Date.now() - Date.parse(job.createdAt ?? "") > PID_RECORDING_GRACE_MS;
}

function describeMissingProcess(job) {
  const pidText = Number.isInteger(job.pid) ? `pid ${job.pid}` : "pid 未記録";
  return job.status === "queued"
    ? `実行器(${pidText})が起動しないまま、ジョブが queued で残っていた。`
    : `ジョブを追跡していたプロセス(${pidText})が無い。`;
}

function buildResolution(job, outcome) {
  const missing = describeMissingProcess(job);
  const base = { phase: "failed", status: "failed", logLine: "" };
  switch (outcome.kind) {
    case "completed":
      return {
        status: "completed",
        phase: "done",
        finalMessage: outcome.finalMessage,
        logLine: `${missing} Codex の会話の記録では番は完了していたため、完了として書き戻した。`
      };
    case "interrupted":
      return {
        ...base,
        phase: "interrupted",
        errorMessage: `${missing} Codex の会話の記録では、番が途中で中断されていた(interrupted)。続けるときは、会話の番号を指定して同じ会話へ続きの言葉を渡す。`
      };
    case "failed":
      return {
        ...base,
        errorMessage: `${missing} Codex の番は失敗で終わっていた: ${outcome.errorMessage ?? "理由の記録なし"}`
      };
    case "notStarted":
      return {
        ...base,
        errorMessage: `${missing} Codex の番は始まっていなかった。実行器が番を始める前に落ちた。ログ: ${job.logFile ?? "なし"}`
      };
    default:
      return {
        ...base,
        errorMessage: `${missing} Codex の番の最後の状態は分からなかった(${outcome.detail})。会話の番号を指定して続きを渡せる。`
      };
  }
}

async function readOutcome(workspaceRoot, job, stored) {
  const threadId = stored.threadId ?? job.threadId ?? null;
  const turnId = stored.turnId ?? job.turnId ?? null;
  if (!threadId || !turnId) {
    return { kind: "notStarted", detail: "会話か番の番号が記録されていない" };
  }
  return readTurnOutcome(workspaceRoot, threadId, turnId);
}

function writeResolution(workspaceRoot, job, stored, resolution) {
  const completedAt = nowIso();
  const common = { status: resolution.status, phase: resolution.phase, pid: null, completedAt };
  const rendered = resolution.finalMessage ? `${resolution.finalMessage.trimEnd()}\n` : undefined;
  const storedPatch = {
    ...stored,
    ...common,
    ...(resolution.errorMessage ? { errorMessage: resolution.errorMessage } : {}),
    ...(rendered
      ? {
          rendered,
          result: { status: 0, threadId: stored.threadId ?? job.threadId ?? null, rawOutput: resolution.finalMessage, touchedFiles: [] }
        }
      : {})
  };
  writeJobFile(workspaceRoot, job.id, storedPatch);
  upsertJob(workspaceRoot, {
    id: job.id,
    ...common,
    ...(resolution.errorMessage ? { errorMessage: resolution.errorMessage } : {})
  });
  if (resolution.logLine || resolution.errorMessage) {
    appendLogLine(job.logFile ?? stored.logFile, resolution.logLine || resolution.errorMessage);
  }
  return { ...job, ...common, errorMessage: resolution.errorMessage ?? null };
}

// 追跡するプロセスが無いのに queued か running で残ったジョブを、Codex の会話の記録に合わせて書き換える。
// 書き換えたジョブの一覧を返す。残したままだと、状態を待つ側が終わらないジョブを待ち続ける。
export async function reconcileOrphanedJobs(cwd) {
  const workspaceRoot = resolveWorkspaceRoot(cwd);
  const orphans = listJobs(workspaceRoot).filter(isOrphaned);
  const resolved = [];
  for (const job of orphans) {
    const stored = readStoredJob(workspaceRoot, job.id) ?? job;
    const outcome = await readOutcome(workspaceRoot, job, stored);
    const resolution = buildResolution(job, outcome);
    resolved.push({ job: writeResolution(workspaceRoot, job, stored, resolution), outcome });
  }
  return resolved;
}
