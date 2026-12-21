export interface ShuffledOption<T> {
  option: T
  originalIndex: number
}

function hashSeed(seed: string): number {
  // FNV-1a 32-bit
  let h = 2166136261
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return h >>> 0
}

function mulberry32(seed: number): () => number {
  let t = seed >>> 0
  return () => {
    t += 0x6d2b79f5
    let x = Math.imul(t ^ (t >>> 15), t | 1)
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61)
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296
  }
}

/**
 * Deterministically shuffles options for a given seed. Returns items paired with
 * their original index so callers can map a displayed selection back to the
 * stored/grading index.
 */
export function shuffleOptions<T>(options: T[], seed: string): ShuffledOption<T>[] {
  const items: ShuffledOption<T>[] = options.map((option, originalIndex) => ({
    option,
    originalIndex,
  }))
  if (items.length <= 1) return items
  const rand = mulberry32(hashSeed(seed))
  for (let i = items.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1))
    ;[items[i], items[j]] = [items[j], items[i]]
  }
  return items
}
