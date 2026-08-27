<template>
  <el-config-provider :locale="zhCn">
    <DefaultLayout>
      <router-view />
    </DefaultLayout>
  </el-config-provider>
</template>

<script setup lang="ts">
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
</script>

<style>
body {
  margin: 0;
  font-family: 'Montserrat', -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans SC', Roboto, 'Helvetica Neue', Arial, sans-serif;
  background: #020617;
  color: #f1f5f9;
}

#app {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
</style>
