<script setup lang="ts">
// The top of every page: its title, below it how to use the page (what is
// written inside the tag), and at the right the page's own buttons (#actions).
defineProps<{ title: string }>();
defineSlots<{ default?(): unknown; actions?(): unknown }>();
</script>

<template>
  <div class="page-header">
    <div class="page-text">
      <h2>{{ title }}</h2>
      <p
        v-if="$slots.default"
        class="page-hint"
      >
        <slot />
      </p>
    </div>
    <div
      v-if="$slots.actions"
      class="page-actions"
    >
      <slot name="actions" />
    </div>
  </div>
</template>

<style scoped>
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  margin-bottom: 20px;
}
h2 {
  margin: 0 0 4px;
  font-size: 19px;
  font-weight: 600;
  color: #1a2433;
}
.page-actions {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
  padding-top: 2px;
}
/* Not enough room for the hint next to the buttons. It gets the whole width
   below them, instead of the buttons a line of their own: the tables that fill
   the window have no height to spare. */
@media (max-width: 1024px) {
  .page-header {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 0 16px;
  }
  .page-text {
    display: contents;
  }
  .page-hint {
    grid-row: 2;
    grid-column: 1 / -1;
  }
  .page-actions {
    flex-wrap: wrap;
    justify-content: flex-end;
    padding: 0 0 2px;
  }
}
@media print {
  .page-actions {
    display: none;
  }
}
</style>
