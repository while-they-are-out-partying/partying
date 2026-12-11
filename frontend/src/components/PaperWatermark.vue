<template>
  <div
    v-if="hasContent"
    class="gp-paper-watermark"
    aria-hidden="true"
    :style="watermarkStyle"
  />
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  centerCode: { type: String, default: '' },
  centerName: { type: String, default: '' },
  examName: { type: String, default: '' },
  examCode: { type: String, default: '' },
})

function escapeXml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;')
}

const centerLine = computed(() =>
  [props.centerCode, props.centerName]
    .map((v) => String(v || '').trim())
    .filter(Boolean)
    .join(' / ')
)

const examLine = computed(() =>
  [props.examName, props.examCode]
    .map((v) => String(v || '').trim())
    .filter(Boolean)
    .join(' / ')
)

const hasContent = computed(() => Boolean(centerLine.value || examLine.value))

const watermarkStyle = computed(() => {
  if (!hasContent.value) return {}

  const line1 = escapeXml(centerLine.value)
  const line2 = escapeXml(examLine.value)
  const maxChars = Math.max(centerLine.value.length, examLine.value.length, 20)
  const textSpan = Math.max(260, maxChars * 7.4)
  const tileW = Math.round(textSpan * 1.15 + 64)
  const rowH = Math.round(textSpan * 0.56 + 76)
  const tileH = rowH * 2

  const renderStamp = (cx, cy) => {
    const line1Y = line2 ? cy - 7 : cy
    const line2Y = line1 ? cy + 11 : cy
    return `<g transform="rotate(-26 ${cx} ${cy})" text-anchor="middle" font-family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif" fill="rgba(32, 36, 44, 0.12)">
      ${line1 ? `<text x="${cx}" y="${line1Y}" font-size="12" font-weight="700" letter-spacing="0.4">${line1}</text>` : ''}
      ${line2 ? `<text x="${cx}" y="${line2Y}" font-size="11" font-weight="600" letter-spacing="0.3">${line2}</text>` : ''}
    </g>`
  }

  const svg = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${tileW}" height="${tileH}" viewBox="0 0 ${tileW} ${tileH}">`,
    renderStamp(tileW / 2, rowH / 2),
    renderStamp(0, rowH * 1.5),
    renderStamp(tileW, rowH * 1.5),
    `</svg>`,
  ].join('')

  return {
    backgroundImage: `url("data:image/svg+xml,${encodeURIComponent(svg)}")`,
    backgroundSize: `${tileW}px ${tileH}px`,
  }
})
</script>

<style scoped>
.gp-paper-watermark {
  position: absolute;
  inset: 0;
  z-index: 10;
  pointer-events: none;
  user-select: none;
  -webkit-user-select: none;
  background-repeat: repeat;
  background-position: 0 0;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}
</style>
