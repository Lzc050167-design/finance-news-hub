<template>
  <div class="admin-dashboard">
    <el-tabs v-model="activeTab" @tab-change="handleTabChange">
      <el-tab-pane label="用户管理" name="users">
        <AdminUsersView />
      </el-tab-pane>
      <el-tab-pane label="新闻管理" name="news">
        <AdminNewsView />
      </el-tab-pane>
      <el-tab-pane label="评论管理" name="comments">
        <AdminCommentsView />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminUsersView from './AdminUsersView.vue'
import AdminNewsView from './AdminNewsView.vue'
import AdminCommentsView from './AdminCommentsView.vue'

const route = useRoute()
const router = useRouter()
const activeTab = ref((route.query.tab as string) || 'users')

function handleTabChange(tab: string) {
  router.replace({ query: { tab } })
}
</script>

<style scoped>
.admin-dashboard {
  max-width: 1200px;
  margin: 20px auto;
  padding: 0 16px;
  color: #f1f5f9;
}

:deep(.el-tabs__item) {
  color: #94a3b8;
}

:deep(.el-tabs__item.is-active) {
  color: #22c55e;
}

:deep(.el-tabs__active-bar) {
  background-color: #22c55e;
}

@media (max-width: 768px) {
  .admin-dashboard {
    margin: 10px auto;
    padding: 0 8px;
  }
}
</style>
