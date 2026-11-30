<template>
  <header class="app-topbar bg-signal-sidebar" :class="sidebarCollapsed ? 'is-collapsed' : ''">
    <ProjectSwitcher />
    <div class="topbar-spacer" />
    <ThemeToggle compact />
    <router-link
      to="/home"
      class="topbar-workbench"
      data-testid="topbar-workbench"
      title="工作台"
      aria-label="工作台"
    >
      <HomeIcon class="h-4 w-4" />
    </router-link>
  </header>
</template>

<script setup lang="ts">
import { HomeIcon } from '@radix-icons/vue'
import ProjectSwitcher from '@/components/chrome/ProjectSwitcher.vue'
import ThemeToggle from '@/components/chrome/ThemeToggle.vue'
import { useSidebarCollapse } from '@/composables/sidebar-collapse'

const { collapsed: sidebarCollapsed } = useSidebarCollapse()
</script>

<style scoped>
.app-topbar {
  position: fixed;
  top: 0;
  right: 0;
  left: 12.5rem;
  z-index: 900;
  display: flex;
  align-items: center;
  gap: 0.75rem;
  height: 3rem;
  padding: 0 1rem;
  border-bottom: 1px solid rgb(255 255 255 / 10%);
  transition: left 200ms ease;
}
.app-topbar.is-collapsed { left: 3.5rem; }
.topbar-spacer { flex: 1; }
.topbar-workbench {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
  border-radius: 0.375rem;
  color: rgb(203 213 225);
  transition: background-color 150ms ease, color 150ms ease;
}
.topbar-workbench:hover { background: rgb(255 255 255 / 6%); color: #fff; }
</style>
