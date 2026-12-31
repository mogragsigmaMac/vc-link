<template>
  <div class="work-page">
    <div class="list">
      <slot />
    </div>
    <slot name="drawer" />
  </div>
</template>

<style scoped>
.work-page {
  position: relative;
  display: flex;
  height: 100%;
}

.list {
  flex: 1;
  min-width: 0;
  padding: var(--space-6);
  overflow-y: auto;
}

@media (max-width: 640px) {
  .list {
    padding: var(--space-4);
  }
}
</style>
