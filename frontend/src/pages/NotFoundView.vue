<template>
  <main class="not-found">
    <div class="surface-card">
      <h1>找不到這個頁面</h1>
      <p class="page-hint">
        網址可能打錯了，或是頁面已經換了位置。
      </p>
      <router-link
        to="/"
        class="link-more"
      >
        回入口頁
      </router-link>
    </div>
  </main>
</template>

<style scoped>
.not-found {
  display: flex;
  justify-content: center;
  padding: 120px 20px;
}
.surface-card {
  width: 100%;
  max-width: 420px;
  text-align: center;
}
.surface-card h1 {
  margin: 0 0 8px;
  font-size: 19px;
  font-weight: 600;
  color: #1a2433;
}
.link-more {
  display: inline-block;
  margin-top: 20px;
}
</style>
