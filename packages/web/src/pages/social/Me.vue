<script setup lang="ts">
import { computed } from 'vue'
import {
  Bell,
  BookHeart,
  Mail,
  MapPin,
  Bookmark,
  ChevronRight,
  FilePenLine,
  Footprints,
  Globe2,
  Images,
  NotebookPen,
  History,
  MessageCircleQuestion,
  Route,
  Settings2,
  Shield,
  Users,
  UsersRound,
} from 'lucide-vue-next'
import { useApp } from '@/store'
import Avatar from '@/components/Avatar.vue'
import Panel from './Panel.vue'
import FootprintMap from '../records/FootprintMap.vue'
const app = useApp()
const journal = [
  { label: '人生地图', detail: '热力与生活半径', path: '/me/life', icon: Globe2 },
  { label: '足迹回忆', detail: '周报、月报与年报', path: '/me/recap', icon: History },
]
const sections = computed(() => [
  [
    ...(!app.me ? [{ label: '我的足迹', path: '/me/records', icon: Footprints }] : []),
    { label: '地点时光胶囊', path: '/me/capsules', icon: Mail },
    { label: '草稿箱', path: '/me/drafts', icon: FilePenLine },
    { label: '私人地点簿', path: '/me/places', icon: MapPin },
    { label: '收藏与关注', path: '/me/favorites', icon: Bookmark },
  ],
  [
    { label: '记录方式与行程', path: '/me/journey', icon: NotebookPen },
    { label: '整理今天', path: '/me/journey?mode=photos', icon: Images },
    { label: '好友与分组', path: '/me/friends', icon: Users },
    { label: '我们的地图册', path: '/me/atlas', icon: BookHeart },
    { label: '我的问答', path: '/me/questions', icon: MessageCircleQuestion },
    { label: '我的饭约', path: '/me/mates', icon: UsersRound },
    ...(app.config.visits_enabled || app.me?.has_visits
      ? [{ label: '我的互助', path: '/me/visits', icon: MapPin }]
      : []),
    { label: '消息与申请', path: '/inbox', icon: Bell },
  ],
  [
    { label: '账号与隐私', path: '/me/settings', icon: Settings2 },
    ...(app.me?.role === 'admin' ? [{ label: '管理中心', path: '/admin', icon: Shield }] : []),
  ],
])
</script>

<template>
  <Panel title="我的" class="profile-page" guest>
    <template #actions>
      <RouterLink v-if="app.me" class="soc-icon" to="/me/settings" aria-label="账号设置"
        ><Settings2
      /></RouterLink>
    </template>
    <div class="soc-stack">
      <div class="soc-card soc-ticket identity">
        <Route class="soc-trail" aria-hidden="true" />
        <RouterLink v-if="app.me" class="soc-row" :to="'/users/' + app.me.id">
          <Avatar :user="app.me" :size="64" />
          <div class="soc-grow">
            <h2 class="soc-ell">{{ app.me.display_name }}</h2>
            <p class="soc-ell">@{{ app.me.handle }}</p>
          </div>
          <span class="profile-link">个人主页<ChevronRight :size="17" /></span>
        </RouterLink>
        <div v-else class="soc-row">
          <div class="soc-grow">
            <h2>登录你的账号</h2>
            <p class="soc-muted">保存足迹，和朋友分享近况。</p>
          </div>
          <RouterLink to="/login?redirect=/me" class="soc-btn primary">登录</RouterLink>
          <RouterLink to="/register?redirect=/me" class="soc-btn ghost">注册</RouterLink>
        </div>
        <p v-if="app.me?.bio" class="bio soc-long">{{ app.me.bio }}</p>
      </div>
      <FootprintMap v-if="app.me" :key="app.me.id" />
      <div v-if="app.me" class="journal-links">
        <RouterLink v-for="item in journal" :key="item.path" :to="item.path">
          <component :is="item.icon" :size="25" />
          <span
            >{{ item.label }}<small>{{ item.detail }}</small></span
          >
          <ChevronRight :size="16" />
        </RouterLink>
      </div>
      <div
        v-for="(section, index) in sections"
        :key="index"
        class="soc-card menu"
        :class="app.me && index === 0 ? 'shortcuts' : 'soc-list'"
      >
        <RouterLink
          v-for="item in section"
          :key="item.path"
          :to="app.me ? item.path : { path: '/login', query: { redirect: item.path } }"
          class="soc-row"
        >
          <span class="menu-icon"><component :is="item.icon" :size="20" /></span>
          <span class="soc-grow">{{ item.label }}</span>
          <span v-if="item.path === '/inbox' && app.unread" class="soc-count">{{ app.unread }}</span>
          <ChevronRight v-if="!app.me || index !== 0" :size="17" class="chevron" />
        </RouterLink>
      </div>
    </div>
  </Panel>
</template>

<style scoped>
.journal-links {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.journal-links a {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 15px 18px;
  border-radius: var(--radius);
  color: var(--brand-strong);
  font-weight: 800;
  background: linear-gradient(115deg, #e3f8d3, #d8f5eb);
  transition: transform 0.2s ease;
}
.journal-links a:last-child {
  color: #81421e;
  background: linear-gradient(115deg, #fff2c7, #ffe4d6);
}
.journal-links a:active {
  transform: scale(0.975);
}
.journal-links small {
  display: block;
  font-weight: 500;
  font-size: 12px;
}
.journal-links svg:last-child {
  margin-left: auto;
}
@media (max-width: 560px) {
  .journal-links a {
    padding: 12px;
    gap: 8px;
  }
  .journal-links svg:last-child {
    display: none;
  }
}
@media (max-width: 365px) {
  .journal-links a {
    padding: 10px;
    gap: 5px;
  }
  .journal-links svg:first-child {
    width: 20px;
  }
  .journal-links small {
    font-size: 11px;
  }
}
.identity {
  padding: 20px 22px;
}
.identity :deep(.user-pic) {
  box-shadow:
    0 0 0 3px white,
    0 4px 14px #11461f24;
  margin: 3px;
}
.identity p {
  font-size: 14px;
  color: #365e44;
}
.profile-link {
  display: flex;
  align-items: center;
  font-size: 13px;
  font-weight: 650;
  color: var(--brand-strong);
  background: var(--surface);
  padding: 9px 9px 9px 14px;
  border-radius: 24px;
  box-shadow: 0 3px 10px #1138240a;
  flex: none;
}
.identity h2 {
  font-size: 24px;
  line-height: 1.35;
}
.identity .bio {
  margin-top: 11px;
}
.menu {
  padding: 8px 20px;
}
.menu .soc-row {
  min-height: 56px;
  padding: 10px 0;
  font-size: 15px;
  font-weight: 600;
}
.menu-icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 13px;
  color: var(--brand);
  background: var(--soft);
}
.shortcuts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.shortcuts .soc-row {
  flex-direction: column;
  gap: 6px;
  font-size: 14px;
}
.shortcuts .menu-icon {
  width: 42px;
  height: 42px;
  border-radius: 16px;
}
.shortcuts a:first-child .menu-icon {
  color: #875411;
  background: #fff1be;
  transform: rotate(-5deg);
}
.shortcuts a:last-child .menu-icon {
  color: #b74622;
  background: #ffe4d6;
  transform: rotate(5deg);
}
.menu .soc-row .chevron {
  color: var(--muted);
}
@media (hover: hover) and (prefers-reduced-motion: no-preference) {
  .menu-icon,
  .profile-link svg {
    transition: transform 180ms;
  }
  .shortcuts a:hover .menu-icon {
    transform: translateY(-3px);
  }
  .identity a:hover .profile-link svg {
    transform: translateX(3px);
  }
}
@media (max-width: 899px) {
  .profile-page {
    padding-top: 8px;
  }
  .profile-page :deep(.soc-head) {
    margin-bottom: 6px;
  }
  .identity {
    padding: 12px 15px;
  }
  .identity :deep(.user-pic) {
    width: 48px !important;
    height: 48px !important;
    font-size: 20px !important;
  }
  .identity h2 {
    font-size: 20px;
  }
  .identity p {
    font-size: 13px;
  }
  .identity .bio {
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    margin-top: 6px;
  }
  .menu {
    padding: 6px 16px;
  }
  .menu .soc-row {
    min-height: 48px;
    padding-block: 8px;
  }
  .shortcuts {
    padding-inline: 8px;
  }
  .shortcuts .soc-row {
    font-size: 13px;
  }
}
</style>
