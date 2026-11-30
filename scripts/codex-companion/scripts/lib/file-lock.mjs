import fs from "node:fs";

import { isProcessAlive } from "./process.mjs";

const RETRY_INTERVAL_MS = 20;
const RENAME_ATTEMPTS = 50;

function sleepSync(ms) {
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
}

// 前提: 同じ状態ファイルを、前景の呼び出し・起動役・実行器・状態を見る呼び出しが、別のプロセスから同時に読み書きする。
// 書き込みの途中のファイルを読むと、JSON が壊れて見え、状態が空として扱われ、全ジョブが消える。
// そのため、書き込みは一時ファイルへ書いてから名前を替え、読み書きの組は排他にする。
export function writeFileAtomic(filePath, text) {
  const temporaryPath = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(temporaryPath, text, "utf8");
  for (let attempt = 1; ; attempt += 1) {
    try {
      fs.renameSync(temporaryPath, filePath);
      return;
    } catch (error) {
      // 注意: Windows は、読まれている最中のファイルへの名前替えを EPERM か EBUSY で断る。読み終わるまで繰り返す。
      const retryable = error?.code === "EPERM" || error?.code === "EBUSY" || error?.code === "EACCES";
      if (!retryable || attempt >= RENAME_ATTEMPTS) {
        fs.rmSync(temporaryPath, { force: true });
        throw error;
      }
      sleepSync(RETRY_INTERVAL_MS);
    }
  }
}

function readLockOwner(lockFile) {
  try {
    return Number(fs.readFileSync(lockFile, "utf8").trim());
  } catch {
    return null;
  }
}

// ロックを持つプロセスが消えたロックは、取り上げる。待つ条件に経過した時間を使わない。
export function withFileLock(lockFile, action) {
  for (;;) {
    try {
      const fd = fs.openSync(lockFile, "wx");
      fs.writeSync(fd, String(process.pid));
      fs.closeSync(fd);
      break;
    } catch (error) {
      if (error?.code !== "EEXIST") {
        throw error;
      }
      const owner = readLockOwner(lockFile);
      if (owner !== null && !isProcessAlive(owner)) {
        fs.rmSync(lockFile, { force: true });
      } else {
        sleepSync(RETRY_INTERVAL_MS);
      }
    }
  }
  try {
    return action();
  } finally {
    fs.rmSync(lockFile, { force: true });
  }
}
