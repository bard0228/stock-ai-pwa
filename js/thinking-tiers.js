/**
 * Shared Gemini thinkingLevel tier definitions, model support table, and clamping logic.
 * Parameter convention: always use `thinkingLevel` (REST) / `thinking_level` (Python SDK),
 * never rewrite to legacy integer `thinking_budget`.
 */

export const THINKING_TIERS = Object.freeze([
  "minimal",
  "low",
  "medium",
  "high",
  "xhigh",
]);

export const MODEL_THINKING_SUPPORT = Object.freeze({
  "gemini-helium": Object.freeze(["minimal", "low", "medium", "high", "xhigh"]),
  "gemini-3.8-flash": Object.freeze(["low", "medium", "high"]),
  "gemini-4-hydrogen": Object.freeze(["low", "medium", "high"]),
});

export const UNKNOWN_MODEL_NOTICE = "未收錄此模型檔位表，將以伺服器驗證為準";

export function normalizeModelName(model) {
  return String(model ?? "").trim().toLowerCase();
}

export function normalizeThinkingTier(tier) {
  return String(tier ?? "").trim().toLowerCase();
}

/**
 * Find supported thinking tiers for a model using longest prefix matching.
 * Returns { model, known, matchedPrefix, tiers }.
 */
export function resolveSupportedTiers(model, supportTable = MODEL_THINKING_SUPPORT) {
  const normalized = normalizeModelName(model);
  if (!normalized) {
    return { model: normalized, known: false, matchedPrefix: null, tiers: null };
  }

  let matchedPrefix = null;
  for (const key of Object.keys(supportTable)) {
    const k = normalizeModelName(key);
    if (!k) continue;
    if (normalized === k || normalized.startsWith(k)) {
      if (matchedPrefix === null || k.length > matchedPrefix.length) {
        matchedPrefix = k;
      }
    }
  }

  if (matchedPrefix === null) {
    return { model: normalized, known: false, matchedPrefix: null, tiers: null };
  }

  const rawKey = Object.keys(supportTable).find((key) => normalizeModelName(key) === matchedPrefix);
  return {
    model: normalized,
    known: true,
    matchedPrefix,
    tiers: Array.from(supportTable[rawKey] || []),
  };
}

/**
 * Clamp a user's desired thinking tier to the nearest supported tier for a given model.
 * Tie-break: when two supported tiers are equidistant, downgrade (smaller index) wins.
 * Never mutates or overwrites the caller's stored desiredTier.
 */
export function clampThinkingTier(model, desiredTier, supportTable = MODEL_THINKING_SUPPORT) {
  const normModel = normalizeModelName(model);
  const normDesired = normalizeThinkingTier(desiredTier) || "medium";
  const resolved = resolveSupportedTiers(normModel, supportTable);

  if (!resolved.known) {
    return {
      model: normModel,
      matchedPrefix: null,
      known: false,
      desiredTier: normDesired,
      effectiveTier: normDesired,
      clamped: false,
      notice: normModel ? UNKNOWN_MODEL_NOTICE : "",
    };
  }

  const supported = resolved.tiers.map(normalizeThinkingTier).filter((t) => THINKING_TIERS.includes(t));
  if (!supported.length || supported.includes(normDesired)) {
    return {
      model: normModel,
      matchedPrefix: resolved.matchedPrefix,
      known: true,
      desiredTier: normDesired,
      effectiveTier: normDesired,
      clamped: false,
      notice: "",
    };
  }

  const desiredIdx = THINKING_TIERS.indexOf(normDesired);
  if (desiredIdx === -1) {
    return {
      model: normModel,
      matchedPrefix: resolved.matchedPrefix,
      known: true,
      desiredTier: normDesired,
      effectiveTier: normDesired,
      clamped: false,
      notice: `未識別思考檔位「${normDesired}」，將以伺服器驗證為準`,
    };
  }

  let bestTier = supported[0];
  let bestIdx = THINKING_TIERS.indexOf(bestTier);
  let bestDist = Math.abs(bestIdx - desiredIdx);

  for (let i = 1; i < supported.length; i++) {
    const candidate = supported[i];
    const candIdx = THINKING_TIERS.indexOf(candidate);
    const dist = Math.abs(candIdx - desiredIdx);
    // Prefer smaller distance; on tie, prefer lower index (conservative downgrade).
    if (dist < bestDist || (dist === bestDist && candIdx < bestIdx)) {
      bestTier = candidate;
      bestIdx = candIdx;
      bestDist = dist;
    }
  }

  const displayModel = resolved.matchedPrefix || normModel;
  return {
    model: normModel,
    matchedPrefix: resolved.matchedPrefix,
    known: true,
    desiredTier: normDesired,
    effectiveTier: bestTier,
    clamped: bestTier !== normDesired,
    notice:
      bestTier !== normDesired
        ? `${displayModel} 不支援 ${normDesired}，已自動調整為 ${bestTier}`
        : "",
  };
}
