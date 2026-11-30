const OPTION_LIKE_SHORT_TOKEN = /^-[A-Za-z][A-Za-z0-9-]*$/;

function throwUnknownOption(token) {
  const shown = token.length > 40 ? `${token.slice(0, 40)}...` : token;
  throw new Error(
    `知らない引数 ${shown} がある。引数は依頼文の前に1つずつ別の引数として書く(依頼文の中に --wait などを混ぜない)。` +
      "依頼文が - で始まるときは、依頼文の前に -- だけの引数を置く。使える引数は --help で見る。"
  );
}

// 注意: 知らない - で始まる語は、黙って依頼文へ混ぜずに失敗させる。--wait や --help が依頼文の一部になり、
// 意図しないジョブが走った実例がある。-- より後ろは、すべて依頼文として読む。
export function parseArgs(argv, config = {}) {
  const valueOptions = new Set(config.valueOptions ?? []);
  const booleanOptions = new Set(config.booleanOptions ?? []);
  const aliasMap = config.aliasMap ?? {};
  const options = {};
  const positionals = [];
  let passthrough = false;

  for (let index = 0; index < argv.length; index += 1) {
    const token = argv[index];

    if (passthrough) {
      positionals.push(token);
      continue;
    }

    if (token === "--") {
      passthrough = true;
      continue;
    }

    if (!token.startsWith("-") || token === "-") {
      positionals.push(token);
      continue;
    }

    if (token.startsWith("--")) {
      const equalsIndex = token.indexOf("=");
      const rawKey = equalsIndex === -1 ? token.slice(2) : token.slice(2, equalsIndex);
      const inlineValue = equalsIndex === -1 ? undefined : token.slice(equalsIndex + 1);
      const key = aliasMap[rawKey] ?? rawKey;

      if (booleanOptions.has(key)) {
        options[key] = inlineValue === undefined ? true : inlineValue !== "false";
        continue;
      }

      if (valueOptions.has(key)) {
        const nextValue = inlineValue ?? argv[index + 1];
        if (nextValue === undefined) {
          throw new Error(`Missing value for --${rawKey}`);
        }
        options[key] = nextValue;
        if (inlineValue === undefined) {
          index += 1;
        }
        continue;
      }

      throwUnknownOption(token);
    }

    const shortKey = token.slice(1);
    const key = aliasMap[shortKey] ?? shortKey;

    if (booleanOptions.has(key)) {
      options[key] = true;
      continue;
    }

    if (valueOptions.has(key)) {
      const nextValue = argv[index + 1];
      if (nextValue === undefined) {
        throw new Error(`Missing value for -${shortKey}`);
      }
      options[key] = nextValue;
      index += 1;
      continue;
    }

    if (OPTION_LIKE_SHORT_TOKEN.test(token)) {
      throwUnknownOption(token);
    }
    positionals.push(token);
  }

  return { options, positionals };
}
