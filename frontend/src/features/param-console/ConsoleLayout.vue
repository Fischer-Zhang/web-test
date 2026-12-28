<script setup lang="ts">
import { computed, watch } from "vue";
import { useRoute } from "vue-router";

import AppLayout from "@/layouts/AppLayout.vue";
import { useAuthStore } from "@/stores/auth";

import { useGridsStore } from "./stores/grids";
import "./style.css";
import { navEntries } from "./utils/navigation";

const route = useRoute();
const auth = useAuthStore();
const tables = useGridsStore();

const entries = computed(() => navEntries(tables.grids, auth.user?.role === "admin"));

// Read once, but asked for on every page: the first try may have failed.
watch(() => route.path, tables.ensureLoaded, { immediate: true });
</script>

<template>
  <AppLayout :entries="entries" />
</template>
