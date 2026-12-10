export const WASTE_CATEGORIES = [
  'Hazardous',
  'Non-Recyclable',
  'Organic',
  'Recyclable',
]

export const WASTE_CATEGORY_COLORS = {
  Hazardous:        '#DC2626',
  'Non-Recyclable': '#D97706',
  Organic:          '#15803D',
  Recyclable:       '#0284C7',
}

export function wasteCategorySlug(category) {
  return String(category || 'unknown')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
}

export function getAiPredictedWasteClass(probabilities) {
  if (!probabilities || typeof probabilities !== 'object') return null
  let bestClass = null
  let bestScore = -1
  for (const [cls, score] of Object.entries(probabilities)) {
    const num = Number(score)
    if (Number.isFinite(num) && num > bestScore) {
      bestScore = num
      bestClass = cls
    }
  }
  return bestClass ? { category: bestClass, score: bestScore } : null
}

export function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}
