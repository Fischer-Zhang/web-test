<script setup lang="ts">
// Element Plus ships English texts ("Select", "Total 187", "OK"/"Cancel").
// The config provider switches every component to Traditional Chinese, and --
// because the first provider also becomes the library's global fallback -- the
// ElMessageBox confirm dialogs (rendered outside this component tree) too.
import zhTw from "element-plus/es/locale/lang/zh-tw";
</script>

<template>
  <el-config-provider :locale="zhTw">
    <router-view />
  </el-config-provider>
</template>
