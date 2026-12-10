<template>
  <div style="height: 260px; position: relative;">
    <Line :data="chartData" :options="mergedOptions" />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Line } from 'vue-chartjs'
import {
  Chart as ChartJS,
  Title,
  Tooltip,
  Legend,
  LineElement,
  PointElement,
  CategoryScale,
  LinearScale,
} from 'chart.js'

ChartJS.register(Title, Tooltip, Legend, LineElement, PointElement, CategoryScale, LinearScale)

const props = defineProps({
  chartData: { type: Object, required: true },
  options: { type: Object, default: () => ({}) },
})

const mergedOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: { position: 'bottom', labels: { boxWidth: 12, color: '#697386' } },
  },
  scales: {
    x: { grid: { display: false }, ticks: { color: '#697386', font: { size: 11 } } },
    y: { grid: { color: '#F1F3F6' }, ticks: { color: '#697386', font: { size: 11 } } },
  },
  ...props.options,
}))
</script>
