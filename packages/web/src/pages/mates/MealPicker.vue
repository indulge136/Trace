<script setup lang="ts">
import { Coffee, MoonStar, Soup, Sun, Sunrise, Sunset } from 'lucide-vue-next'
import { mealTypes, type MealType } from './mates'

defineProps<{ search?: boolean }>()
const meal = defineModel<MealType>({ required: true })
const icons = { 早餐: Sunrise, 午餐: Sun, 下午茶: Coffee, 晚餐: Sunset, 夜宵: MoonStar, 不限餐次: Soup }
</script>

<template>
  <div class="meals" role="group" aria-label="餐次">
    <button
      v-for="item in mealTypes"
      :key="item"
      type="button"
      :aria-pressed="meal === item"
      @click="meal = item"
    >
      <component :is="icons[item]" :size="21" />
      {{ item === '不限餐次' ? (search ? '全部' : '不限') : item }}
    </button>
  </div>
</template>

<style scoped>
.meals {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: clamp(3px, 1vw, 9px);
}
button {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 7px;
  min-height: 48px;
  border-radius: 16px;
  padding: 8px 0;
  background: #fffefa;
  border: 1px solid #efe9d8;
  font-weight: 650;
  color: #554633;
  transition:
    color 0.18s,
    background-color 0.18s,
    border-color 0.18s;
}
svg {
  color: #995413;
  fill: #ffe298;
  transition: transform 0.24s cubic-bezier(0.2, 1.6, 0.55, 1);
}
button:last-child svg {
  color: #716195;
  fill: #e4d5ff;
}
button:nth-child(4) svg {
  color: #915234;
  fill: #ffd4b7;
}
button:hover {
  border-color: #6db789;
}
button[aria-pressed='true'] {
  color: white;
  background: var(--brand);
  border-color: var(--brand);
  box-shadow: 0 4px 9px #07551c14;
}
button[aria-pressed='true'] svg {
  color: var(--sun);
  fill: #388752;
  transform: rotate(-8deg) scale(1.1);
}
@media (max-width: 700px) {
  button {
    flex-direction: column;
    gap: 4px;
    font-size: clamp(12px, 3.5vw, 14px);
    border-radius: 13px;
  }
}
</style>
