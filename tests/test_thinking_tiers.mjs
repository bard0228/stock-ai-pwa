import assert from "node:assert/strict";
import test from "node:test";
import {
  THINKING_TIERS,
  MODEL_THINKING_SUPPORT,
  normalizeModelName,
  normalizeThinkingTier,
  resolveSupportedTiers,
  clampThinkingTier,
} from "../js/thinking-tiers.js";

test("THINKING_TIERS is ordered minimal -> xhigh", () => {
  assert.deepEqual(THINKING_TIERS, ["minimal", "low", "medium", "high", "xhigh"]);
  assert.deepEqual(MODEL_THINKING_SUPPORT["gemini-helium"], THINKING_TIERS);
  assert.deepEqual(MODEL_THINKING_SUPPORT["gemini-3.8-flash"], ["low", "medium", "high"]);
  assert.deepEqual(MODEL_THINKING_SUPPORT["gemini-4-hydrogen"], ["low", "medium", "high"]);
});

test("helium + minimal -> minimal (unchanged)", () => {
  const res = clampThinkingTier("gemini-helium", "minimal");
  assert.equal(res.known, true);
  assert.equal(res.desiredTier, "minimal");
  assert.equal(res.effectiveTier, "minimal");
  assert.equal(res.clamped, false);
  assert.equal(res.notice, "");
});

test("3.8-flash + minimal -> low (auto upgrade)", () => {
  const res = clampThinkingTier("gemini-3.8-flash", "minimal");
  assert.equal(res.known, true);
  assert.equal(res.desiredTier, "minimal");
  assert.equal(res.effectiveTier, "low");
  assert.equal(res.clamped, true);
  assert.match(res.notice, /gemini-3\.8-flash 不支援 minimal，已自動調整為 low/);
});

test("3.8-flash + xhigh -> high (auto downgrade)", () => {
  const res = clampThinkingTier("gemini-3.8-flash", "xhigh");
  assert.equal(res.known, true);
  assert.equal(res.desiredTier, "xhigh");
  assert.equal(res.effectiveTier, "high");
  assert.equal(res.clamped, true);
  assert.match(res.notice, /gemini-3\.8-flash 不支援 xhigh，已自動調整為 high/);
});

test("custom prefix, whitespace and uppercase hit model table", () => {
  assert.equal(normalizeModelName("  GEMINI-3.8-FLASH  "), "gemini-3.8-flash");
  assert.equal(normalizeThinkingTier("  MINIMAL "), "minimal");
  const hit = resolveSupportedTiers("  GEMINI-3.8-FLASH-PREVIEW  ");
  assert.equal(hit.known, true);
  assert.equal(hit.matchedPrefix, "gemini-3.8-flash");
  assert.deepEqual(hit.tiers, ["low", "medium", "high"]);

  const res = clampThinkingTier("  GEMINI-3.8-FLASH  ", "  MINIMAL  ");
  assert.equal(res.effectiveTier, "low");
  assert.equal(res.desiredTier, "minimal");
  assert.equal(res.clamped, true);
});

test("equal distance tie-break prefers downgrade (lower index)", () => {
  // With custom supported set ["minimal", "medium"], "low" (idx 1) is equidistant to minimal (0) and medium (2).
  const res = clampThinkingTier("custom-model", "low", {
    "custom-model": ["minimal", "medium"],
  });
  assert.equal(res.effectiveTier, "minimal");
  assert.equal(res.clamped, true);
});

test("gemini-4-hydrogen clamps minimal -> low and xhigh -> high", () => {
  assert.equal(clampThinkingTier("gemini-4-hydrogen", "minimal").effectiveTier, "low");
  assert.equal(clampThinkingTier("gemini-4-hydrogen", "xhigh").effectiveTier, "high");
  assert.equal(clampThinkingTier("gemini-4-hydrogen", "medium").clamped, false);
});

test("unknown model keeps desiredTier and emits fallback warning", () => {
  const res = clampThinkingTier("gemini-99-experimental", "xhigh");
  assert.equal(res.known, false);
  assert.equal(res.desiredTier, "xhigh");
  assert.equal(res.effectiveTier, "xhigh");
  assert.equal(res.clamped, false);
  assert.equal(res.notice, "未收錄此模型檔位表，將以伺服器驗證為準");
});

test("switching model back to gemini-helium restores desiredTier minimal", () => {
  const desired = "minimal";
  const step1 = clampThinkingTier("gemini-3.8-flash", desired);
  assert.equal(step1.effectiveTier, "low");
  assert.equal(step1.desiredTier, "minimal");

  const step2 = clampThinkingTier("gemini-helium", step1.desiredTier);
  assert.equal(step2.effectiveTier, "minimal");
  assert.equal(step2.clamped, false);
});
