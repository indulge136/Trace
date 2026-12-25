<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, post } from '@/api/client'
import { useApp } from '@/store'
import type { Page, Place, User } from '@/types'
import PlacePicker from '@/components/PlacePicker.vue'
import { placeKind, update, timeText } from './shared'

interface Correction {
  id: string
  version: number
  author: User
  place: Place
  body: string
  created_at: string
}
const app = useApp()
const router = useRouter()
const items = ref<Correction[]>([])
const cursor = ref<string | null>(null)
const selected = ref<Place | null>(null)
const parent = ref<Place | null>(null)
const target = ref<Place | null>(null)
const name = ref('')
const description = ref('')
const lat = ref<string | number>('')
const lon = ref<string | number>('')
const aliases = ref('')
const error = ref('')
const busy = ref(false)
function choose(p: Place | null) {
  selected.value = p
  parent.value = p?.path?.at(-2) || null
  target.value = null
  name.value = p?.name || ''
  description.value = p?.description || ''
  aliases.value = p?.aliases.join('，') || ''
  lat.value = p?.lat ?? ''
  lon.value = p?.lon ?? ''
}
async function load(more = false) {
  try {
    const data = await api<Page<Correction>>(
      '/admin/places/corrections' + (more && cursor.value ? '?cursor=' + cursor.value : ''),
    )
    items.value = more ? items.value.concat(data.items) : data.items
    cursor.value = data.next_cursor
  } catch (e) {
    error.value = (e as Error).message
  }
}
async function change(action: 'resolve' | 'save' | 'merge', issue?: Correction) {
  if (busy.value) return
  error.value = ''
  if (
    action === 'merge' &&
    !(await app.confirm(
      '确认把「' + selected.value?.name + '」并入「' + target.value?.name + '」？相关内容将迁移到目标地点。',
    ))
  )
    return
  busy.value = true
  try {
    if (action === 'resolve' && issue) {
      await update('/admin/places/corrections/' + issue.id, 'PUT', issue.version)
      await load()
    } else if (action === 'merge' && selected.value && target.value) {
      choose(
        await post<Place>('/admin/places/merge', {
          source_id: selected.value.id,
          target_id: target.value.id,
        }),
      )
    } else if (selected.value) {
      const patch = {
        name: name.value.trim(),
        description: description.value.trim(),
        parent_id: parent.value?.id || null,
        aliases: aliases.value
          .split(/[，,]/)
          .map((s) => s.trim())
          .filter(Boolean),
        lat: lat.value === '' ? null : Number(lat.value),
        lon: lon.value === '' ? null : Number(lon.value),
      }
      choose(await update<Place>('/places/' + selected.value.id, 'PATCH', selected.value.version || 1, patch))
    }
    app.toast('地点目录已更新', 'success')
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    busy.value = false
  }
}
onMounted(() => {
  if (app.me?.role !== 'admin') {
    router.replace('/me')
    return
  }
  load()
})
</script>

<template>
  <section v-if="app.me?.role === 'admin'" class="page stack">
    <header class="page-title">
      <h1>地点管理</h1>
      <RouterLink class="btn" to="/admin">管理中心</RouterLink>
    </header>
    <div class="card stack">
      <div class="field">
        编辑公共地点<PlacePicker :model-value="selected" public-only @update:model-value="choose" />
      </div>
      <template v-if="selected">
        <label class="field"
          >{{ placeKind[selected.kind] }}名称<input maxlength="100" v-model="name"
        /></label>
        <div v-if="selected.kind !== 'city'" class="field">
          所属城市或区域<PlacePicker
            v-model="parent"
            parent-only
            public-only
            placeholder="选择或新建上级地区"
          />
        </div>
        <label class="field">别名（用逗号分隔）<input v-model="aliases" /></label>
        <label class="field">描述<textarea v-model="description" maxlength="1000" rows="3" /></label>
        <div class="row">
          <label class="field">纬度<input v-model="lat" type="number" step="any" min="-90" max="90" /></label
          ><label class="field"
            >经度<input v-model="lon" type="number" step="any" min="-180" max="180"
          /></label>
        </div>
        <button class="btn primary" :disabled="busy || !name.trim()" @click="change('save')">保存修改</button>
        <details>
          <summary>合并重复地点</summary>
          <div class="stack">
            <PlacePicker v-model="target" public-only placeholder="搜索合并后的目标地点" />
            <button
              :disabled="busy || !target || target.id === selected.id || target.kind !== selected.kind"
              class="btn danger"
              @click="change('merge')"
            >
              将当前地点并入所选目标
            </button>
          </div>
        </details>
      </template>
    </div>
    <h2>待核实的纠错</h2>
    <div v-if="error" class="error">{{ error }}</div>
    <div v-else-if="!items.length" class="card empty">没有待核实的纠错</div>
    <article v-for="item in items" :key="item.id" class="card stack">
      <RouterLink :to="'/places/' + item.place.id"
        ><b>{{ item.place.name }}</b></RouterLink
      >
      <span class="muted small">{{ item.author.display_name }} · {{ timeText(item.created_at) }}</span>
      <p>{{ item.body }}</p>
      <div class="row">
        <button class="btn" @click="choose(item.place)">载入编辑区</button
        ><button :disabled="busy" class="btn primary" @click="change('resolve', item)">已核实</button>
      </div>
    </article>
    <button v-if="cursor" class="btn" @click="load(true)">更多纠错</button>
  </section>
</template>

<style scoped>
summary {
  cursor: pointer;
  color: var(--brand);
  padding-block: 8px;
}
h2 {
  font-size: 18px;
  margin: 8px 0 0;
}
p {
  margin: 0;
  overflow-wrap: anywhere;
}
.row .field {
  min-width: 0;
  flex: 1;
}
</style>
