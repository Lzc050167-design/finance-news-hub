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
/* Body bg/font handled by Tailwind @layer base in tailwind.css */
#app {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
</style>
