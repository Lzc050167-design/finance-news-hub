<template>
  <div class="admin-comments-view">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>评论管理</h2>
          <el-select v-model="statusFilter" placeholder="状态筛选" clearable @change="fetchComments" style="width: 150px">
            <el-option label="全部" value="" />
            <el-option label="待审核" value="pending" />
            <el-option label="已通过" value="approved" />
            <el-option label="已拒绝" value="rejected" />
          </el-select>
        </div>
      </template>

      <div class="table-wrapper">
      <el-table :data="comments" v-loading="loading" stripe style="width: 100%">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column label="用户" width="120">
          <template #default="{ row }">
            {{ row.user?.username || '未知用户' }}
          </template>
        </el-table-column>
        <el-table-column prop="content" label="评论内容" min-width="200" show-overflow-tooltip />
        <el-table-column label="新闻ID" width="90" prop="news_id" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small">
              {{ statusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">
            {{ formatDate(row.created_at) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="240" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.status !== 'approved'"
              type="success"
              size="small"
              @click="handleApprove(row.id)"
            >
              通过
            </el-button>
            <el-button
              v-if="row.status !== 'rejected'"
              type="warning"
              size="small"
              @click="handleReject(row.id)"
            >
              拒绝
            </el-button>
            <el-button
              type="danger"
              size="small"
              @click="handleDelete(row.id)"
            >
              删除
            </el-button>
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
          @current-change="fetchComments"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import client from '@/api/client'
import { utcDate } from '@/utils/reading'
import type { Comment } from '@/types'

const comments = ref<Comment[]>([])
const loading = ref(false)
const currentPage = ref(1)
const pageSize = 20
const total = ref(0)
const statusFilter = ref('')

function statusTagType(status: string): '' | 'success' | 'warning' | 'info' {
  switch (status) {
    case 'approved': return 'success'
    case 'rejected': return 'warning'
    case 'pending': return 'info'
    default: return ''
  }
}

function statusLabel(status: string): string {
  switch (status) {
    case 'approved': return '已通过'
    case 'rejected': return '已拒绝'
    case 'pending': return '待审核'
    default: return status
  }
}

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

async function fetchComments() {
  loading.value = true
  try {
    const params: Record<string, any> = {
      page: currentPage.value,
      page_size: pageSize,
    }
    if (statusFilter.value) {
      params.status = statusFilter.value
    }
    const response = await client.get('/v1/admin/comments', { params })
    const data = response.data
    comments.value = Array.isArray(data) ? data : (data.items || [])
    total.value = data.total ?? comments.value.length
  } catch (error) {
    console.error('Failed to fetch comments:', error)
    ElMessage.error('获取评论列表失败')
  } finally {
    loading.value = false
  }
}

async function handleApprove(id: number) {
  try {
    await client.put(`/v1/admin/comments/${id}`, { status: 'approved' })
    ElMessage.success('评论已通过')
    await fetchComments()
  } catch (error) {
    ElMessage.error('操作失败')
    console.error('Failed to approve comment:', error)
  }
}

async function handleReject(id: number) {
  try {
    await client.put(`/v1/admin/comments/${id}`, { status: 'rejected' })
    ElMessage.success('评论已拒绝')
    await fetchComments()
  } catch (error) {
    ElMessage.error('操作失败')
    console.error('Failed to reject comment:', error)
  }
}

async function handleDelete(id: number) {
  try {
    await ElMessageBox.confirm('确定要删除这条评论吗？此操作不可恢复。', '确认删除', {
      type: 'warning'
    })
    await client.delete(`/v1/comments/${id}`)
    ElMessage.success('评论已删除')
    await fetchComments()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('删除失败')
      console.error('Failed to delete comment:', error)
    }
  }
}

onMounted(() => {
  fetchComments()
})
</script>

<style scoped>
.admin-comments-view {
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
  .pagination-wrapper {
    overflow-x: auto;
    justify-content: flex-start;
  }
}
</style>
