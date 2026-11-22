<template>
  <div class="admin-users-view">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>用户管理</h2>
          <div class="filters">
            <el-input
              v-model="keyword"
              placeholder="搜索用户名/邮箱"
              clearable
              style="width: 200px"
              @clear="fetchUsers"
              @keyup.enter="fetchUsers"
            />
            <el-select v-model="roleFilter" placeholder="角色筛选" clearable style="width: 120px" @change="fetchUsers">
              <el-option label="全部" value="" />
              <el-option label="管理员" value="admin" />
              <el-option label="普通用户" value="user" />
            </el-select>
            <el-select v-model="statusFilter" placeholder="状态筛选" clearable style="width: 120px" @change="fetchUsers">
              <el-option label="全部" value="" />
              <el-option label="正常" value="active" />
              <el-option label="已封禁" value="banned" />
            </el-select>
          </div>
        </div>
      </template>

      <div class="table-wrapper">
        <el-table :data="users" v-loading="loading" stripe style="width: 100%">
          <el-table-column prop="id" label="ID" width="70" />
          <el-table-column prop="username" label="用户名" width="150" />
          <el-table-column prop="email" label="邮箱" min-width="200" />
          <el-table-column label="角色" width="100">
            <template #default="{ row }">
              <el-tag :type="row.role === 'admin' ? 'danger' : ''" size="small">
                {{ row.role === 'admin' ? '管理员' : '普通用户' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="row.is_active ? 'success' : 'info'" size="small">
                {{ row.is_active ? '正常' : '已封禁' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="注册时间" width="170">
            <template #default="{ row }">
              {{ formatDate(row.created_at) }}
            </template>
          </el-table-column>
          <el-table-column label="操作" width="120" fixed="right">
            <template #default="{ row }">
              <el-button
                v-if="row.is_active && row.role !== 'admin'"
                type="danger"
                size="small"
                @click="handleBan(row)"
              >
                封禁
              </el-button>
              <el-button
                v-else-if="!row.is_active"
                type="success"
                size="small"
                @click="handleUnban(row)"
              >
                解封
              </el-button>
              <span v-else style="color: #909399; font-size: 12px">—</span>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div v-if="total > 0" class="pagination-wrapper">
        <el-pagination
          v-model:current-page="currentPage"
          :page-size="pageSize"
          :total="total"
          layout="prev, pager, next, total"
          @current-change="fetchUsers"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminListUsers, adminBanUser, adminUnbanUser } from '@/api/admin'
import { utcDate } from '@/utils/reading'
import type { User } from '@/types'

const users = ref<User[]>([])
const loading = ref(false)
const currentPage = ref(1)
const pageSize = 20
const total = ref(0)
const keyword = ref('')
const roleFilter = ref('')
const statusFilter = ref('')

function formatDate(dateStr: string | null): string {
  if (!dateStr) return ''
  const date = utcDate(dateStr)
  if (!date) return ''
  return date.toLocaleDateString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}

async function fetchUsers() {
  loading.value = true
  try {
    const response = await adminListUsers({
      page: currentPage.value,
      page_size: pageSize,
      keyword: keyword.value || undefined,
      role_filter: roleFilter.value || undefined,
      status_filter: statusFilter.value || undefined,
    })
    const data = response.data
    users.value = data.items || []
    total.value = data.total || 0
  } catch (error) {
    console.error('Failed to fetch users:', error)
    ElMessage.error('获取用户列表失败')
  } finally {
    loading.value = false
  }
}

async function handleBan(user: User) {
  try {
    await ElMessageBox.confirm(
      `确定要封禁用户「${user.username}」吗？封禁后该用户将无法登录。`,
      '确认封禁',
      { type: 'warning' }
    )
    await adminBanUser(user.id)
    ElMessage.success(`用户「${user.username}」已封禁`)
    await fetchUsers()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('封禁失败')
      console.error('Failed to ban user:', error)
    }
  }
}

async function handleUnban(user: User) {
  try {
    await adminUnbanUser(user.id)
    ElMessage.success(`用户「${user.username}」已解封`)
    await fetchUsers()
  } catch (error) {
    ElMessage.error('解封失败')
    console.error('Failed to unban user:', error)
  }
}

onMounted(() => {
  fetchUsers()
})
</script>

<style scoped>
.admin-users-view {
  max-width: 1100px;
  margin: 0 auto;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  background: rgba(15, 23, 42, 0.45);
  border: 1px solid rgba(148, 163, 184, 0.08);
  border-radius: 8px;
  padding: 12px 16px;
}

.card-header h2 {
  margin: 0;
  font-size: 18px;
  color: #f1f5f9;
}

.filters {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.table-wrapper {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  background: rgba(15, 23, 42, 0.45);
  border: 1px solid rgba(148, 163, 184, 0.08);
  border-radius: 8px;
}

.pagination-wrapper {
  display: flex;
  justify-content: center;
  margin-top: 20px;
  color: #94a3b8;
}

@media (max-width: 768px) {
  .card-header {
    flex-direction: column;
    align-items: flex-start;
  }
  .card-header h2 {
    font-size: 16px;
  }
  .filters {
    width: 100%;
  }
  .filters .el-input,
  .filters .el-select {
    flex: 1;
    min-width: 120px;
  }
  .pagination-wrapper {
    overflow-x: auto;
    justify-content: flex-start;
  }
}
</style>
