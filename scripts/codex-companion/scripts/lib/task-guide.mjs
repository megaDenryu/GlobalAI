import path from "node:path";
import { fileURLToPath } from "node:url";

const COMPANION_SCRIPT = path.resolve(fileURLToPath(new URL("../codex-companion.mjs", import.meta.url)));

// このスクリプト自身を呼ぶコマンドの先頭部分。出力へ書くコマンドの例を、そのままコピーして使えるようにする。
export function companionCommand(subcommand) {
  return `node "${COMPANION_SCRIPT.replaceAll("\\", "/")}" ${subcommand}`;
}

// 最初の呼び出しの出力の最後に付ける、会話の番号とジョブの番号と、続け方。
// 続きの言葉は、会話の番号を指定して同じ会話へ渡す。直前の会話を推測して選ぶ --resume-last は使わない。
export function renderTaskGuide(job) {
  const lines = ["", "---", `ジョブの番号: ${job.id}`];
  if (job.threadId) {
    lines.push(`会話の番号: ${job.threadId}`);
    lines.push(
      `続けるとき: ${companionCommand(`task --background --thread ${job.threadId}`)}${job.write ? " --write" : ""} --model <モデル> --effort <effort> "<続きの言葉>"`
    );
  } else {
    lines.push("会話の番号: まだ分からない(Codex の会話が始まる前)");
  }
  lines.push(`状態: ${companionCommand(`status ${job.id}`)}`);
  return `${lines.join("\n")}\n`;
}
