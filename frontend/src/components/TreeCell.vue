<script setup lang="ts">
// The cell that shows the tree: indented by level, with a button to collapse
// what is below.
defineProps<{ depth: number; hasChildren: boolean; collapsed: boolean }>();
defineEmits<{ toggle: [] }>();
</script>

<template>
  <div
    class="tree-cell"
    :style="{ paddingLeft: `${(depth - 1) * 18}px` }"
  >
    <button
      v-if="hasChildren"
      type="button"
      class="tree-toggle"
      :class="{ 'is-collapsed': collapsed }"
      :aria-expanded="!collapsed"
      :title="collapsed ? '展開下層' : '收合下層'"
      @click="$emit('toggle')"
    />
    <span
      v-else
      class="tree-toggle"
    />
    <slot />
  </div>
</template>

<style scoped>
.tree-cell {
  display: flex;
  align-items: center;
  gap: 4px;
}
.tree-toggle {
  position: relative;
  flex: 0 0 18px;
  height: 18px;
  padding: 0;
  border: 0;
  background: none;
}
button.tree-toggle {
  cursor: pointer;
  border-radius: 4px;
}
button.tree-toggle:hover {
  background: #e6ebf5;
}
button.tree-toggle::before {
  content: "";
  position: absolute;
  top: 7px;
  left: 5px;
  border: 4px solid transparent;
  border-top-color: #5a6478;
  border-bottom-width: 0;
}
button.tree-toggle.is-collapsed::before {
  transform: rotate(-90deg);
}
</style>
