import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { reconcileOrphanedJobs } from "./orphaned-jobs.mjs";
import { listJobs, upsertJob, writeJobFile } from "./state.mjs";
import { readStoredJob } from "./job-control.mjs";
import { appendLogLine, nowIso } from "./tracked-jobs.mjs";

const COMPANION_SCRIPT = path.resolve(fileURLToPath(new URL("../codex-companion.mjs", import.meta.url)));

// 実行器の起動の確認だけに使う。Codex の仕事の長さを区切る値ではなく、仕事はこの後も走り続ける。
const START_HANDSHAKE_MS = 30 * 1000;
const START_POLL_INTERVAL_MS = 250;
const END_POLL_INTERVAL_MS = 2000;
const MISSING_JOB_RETRIES = 25;
const MISSING_JOB_RETRY_INTERVAL_MS = 20;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function isActiveStatus(status) {
  return status === "queued" || status === "running";
}

function findJob(workspaceRoot, jobId) {
  return listJobs(workspaceRoot).find((job) => job.id === jobId) ?? null;
}

// 状態ファイルの名前替えの瞬間に、読み手がファイルを見失うことがある。見つからないときは、数回読み直してから失敗にする。
async function requireJob(workspaceRoot, jobId) {
  for (let attempt = 0; attempt < MISSING_JOB_RETRIES; attempt += 1) {
    const job = findJob(workspaceRoot, jobId);
    if (job) {
      return job;
    }
    await sleep(MISSING_JOB_RETRY_INTERVAL_MS);
  }
  throw new Error(`ジョブ ${jobId} が状態ファイルに無い。`);
}

// 注意: 実行器(task-worker)を呼んだ側の子にしない。呼んだ側が Bash のタイムアウトなどで木ごと止められると、
// 子の実行器も止まり、Codex の番が切れる(2026-11-30 に起きた)。短命の起動役(task-launcher)を挟み、
// 起動役が実行器を起こして終わることで、実行器の親を残さない。
export function spawnTaskLauncher(cwd, jobId) {
  const child = spawn(process.execPath, [COMPANION_SCRIPT, "task-launcher", "--cwd", cwd, "--job-id", jobId], {
    cwd,
    env: process.env,
    detached: true,
    stdio: "ignore",
    windowsHide: true
  });
  child.unref();
  return child;
}

// 起動役の本体。実行器を起こして pid を記録し、すぐ終わる。実行器の標準出力と標準エラーはジョブのログへ書く。
export function runTaskLauncher(cwd, workspaceRoot, jobId) {
  const stored = readStoredJob(workspaceRoot, jobId);
  if (!stored) {
    throw new Error(`ジョブ ${jobId} の記録が無い。`);
  }
  const logFd = stored.logFile ? fs.openSync(stored.logFile, "a") : "ignore";
  const worker = spawn(process.execPath, [COMPANION_SCRIPT, "task-worker", "--cwd", cwd, "--job-id", jobId], {
    cwd,
    env: process.env,
    detached: true,
    stdio: ["ignore", logFd, logFd],
    windowsHide: true
  });
  worker.unref();
  if (typeof logFd === "number") {
    fs.closeSync(logFd);
  }

  const latest = readStoredJob(workspaceRoot, jobId) ?? stored;
  if (latest.status === "queued") {
    writeJobFile(workspaceRoot, jobId, { ...latest, pid: worker.pid ?? null });
    upsertJob(workspaceRoot, { id: jobId, pid: worker.pid ?? null });
  }
}

// 実行器が番を始める前に落ちたとき、ジョブを失敗として残す。残さないと、ジョブは queued のまま状態を待つ側を待たせる。
export function markJobFailedBeforeRun(workspaceRoot, jobId, error) {
  const errorMessage = error instanceof Error ? error.message : String(error);
  const stored = readStoredJob(workspaceRoot, jobId);
  const completedAt = nowIso();
  if (stored) {
    writeJobFile(workspaceRoot, jobId, { ...stored, status: "failed", phase: "failed", pid: null, errorMessage, completedAt });
    appendLogLine(stored.logFile, `実行器が番を始める前に失敗した: ${errorMessage}`);
  }
  upsertJob(workspaceRoot, { id: jobId, status: "failed", phase: "failed", pid: null, errorMessage, completedAt });
}

// 実行器が番を始め、会話の番号が分かるまで(または、ジョブが終わるか実行器が消えるまで)待つ。
export async function waitForTaskStart(workspaceRoot, jobId) {
  const deadline = Date.now() + START_HANDSHAKE_MS;
  for (;;) {
    await reconcileOrphanedJobs(workspaceRoot);
    const job = await requireJob(workspaceRoot, jobId);
    if (!isActiveStatus(job.status) || (job.status === "running" && job.threadId) || Date.now() >= deadline) {
      return job;
    }
    await sleep(START_POLL_INTERVAL_MS);
  }
}

// ジョブが終わるまで待つ。待つのをやめる条件に、経過した時間を使わない。実行器が消えたジョブは、
// 会話の記録に合わせて書き換えられて終わる。
export async function waitForTaskEnd(workspaceRoot, jobId) {
  for (;;) {
    await reconcileOrphanedJobs(workspaceRoot);
    const job = await requireJob(workspaceRoot, jobId);
    if (!isActiveStatus(job.status)) {
      return job;
    }
    await sleep(END_POLL_INTERVAL_MS);
  }
}
