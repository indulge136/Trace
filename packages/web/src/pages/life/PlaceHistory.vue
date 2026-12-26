<script setup lang="ts">
import { computed } from 'vue'
import { spotsOf, useJournal } from './journal'
import RevisitShelf from './RevisitShelf.vue'

const props = defineProps<{ placeId: string; focus?: string }>()
// Preserve a specifically chosen reference only on the owner's just-saved detail page.
const reference = props.focus ? history.state?.revisitPhoto : undefined
const { entries } = useJournal(props.placeId)
const places = computed(() => spotsOf(entries.value))
</script>
<template>
  <RevisitShelf :places="places" compact :focus="focus" :reference="reference" />
</template>
