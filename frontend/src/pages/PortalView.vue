<script setup lang="ts">
import { computed } from "vue";

import PageHeader from "@/components/PageHeader.vue";
import { features } from "@/router/features";
import { useAuthStore } from "@/stores/auth";

// The home page, right after logging in: one card for every function in
// src/features, and for administrators what belongs to the site as a whole.
const auth = useAuthStore();

const functions = features
  .filter((feature) => !feature.hidden)
  .map(({ key, title, description }) => ({ title, description, to: `/${key}` }));

const administration = [
  { title: "使用者管理", description: "建立帳號、設定角色、重設密碼、強制登出", to: "/admin/users" },
];

const sections = computed(() => [
  { title: "選擇要使用的功能", cards: functions },
  ...(auth.user?.role === "admin" ? [{ title: "系統管理", cards: administration }] : []),
]);
</script>

<template>
  <div>
    <section
      v-for="section in sections"
      :key="section.title"
      class="section"
    >
      <PageHeader :title="section.title" />
      <div class="cards">
        <router-link
          v-for="card in section.cards"
          :key="card.to"
          :to="card.to"
          class="surface-card card"
        >
          <span
            class="name-mark"
            aria-hidden="true"
          >{{ card.title.charAt(0) }}</span>
          <div>
            <h3>{{ card.title }}</h3>
            <p class="page-hint">
              {{ card.description }}
            </p>
          </div>
        </router-link>
      </div>
    </section>
  </div>
</template>

<style scoped>
.section + .section {
  margin-top: 40px;
}
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr));
  gap: 20px;
}
.card {
  display: flex;
  align-items: center;
  gap: 16px;
  text-decoration: none;
  transition:
    box-shadow 0.15s,
    transform 0.15s;
}
.card:hover {
  box-shadow:
    0 2px 4px rgba(16, 24, 40, 0.06),
    0 12px 24px rgba(16, 24, 40, 0.1);
  transform: translateY(-1px);
}
.card h3 {
  margin: 0 0 4px;
  font-size: 16px;
  font-weight: 600;
  color: #1a2433;
}
</style>
