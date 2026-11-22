<template>
  <div class="admin-news-view">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>新闻管理</h2>
          <div class="filters">
            <el-input
              v-model="keyword"
              placeholder="搜索标题"
              clearable
              style="width: 200px"
              @clear="fetchNews"
              @keyup.enter="fetchNews"
            />
            <el-select v-model="statusFilter" placeholder="状态筛选" clearable style="width: 130px" @change="fetchNews">
              <el-option label="全部" value="" />
              <el-option label="已发布" value="published" />
              <el-option label="已归档" value="archived" />
              <el-option label="已下架" value="removed" />
            </el-select>
          </div>
        </div>
      </template>

      <div class="table-wrapper">
        <el-table :data="newsList" v-loading="loading" stripe style="width: 100%">
          <el-table-column prop="id" label="ID" width="70" />
          <el-table-column prop="title" label="标题" min-width="250" show-overflow-tooltip />
          <el-table-column prop="source_name" label="来源" width="120" />
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="statusTagType(row.status)" size="small">
                {{ statusLabel(row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="发布时间" width="170">
            <template #default="{ row }">
              {{ formatDate(row.published_at) }}
            </template>
          </el-table-column>
          <el-table-column label="操作" width="200" fixed="right">
            <template #default="{ row }">
              <el-button
                v-if="row.status === 'published'"
                type="warning"
                size="small"
                @click="handleArchive(row.id)"
              >
                归档
              </el-button>
              <el-button
                v-if="row.status === 'published'"
                type="danger"
                size="small"
                @click="handleRemove(row.id)"
              >
                下架
              </el-button>
              <el-button
                v-if="row.status !== 'published'"
                type="success"
                size="small"
                @click="handlePublish(row.id)"
              >
                恢复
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
          @current-change="fetchNews"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminListNews, adminUpdateNewsStatus } from '@/api/admin'
import { utcDate } from '@/utils/reading'

interface NewsItem {
  id: number
  title: string
  summary?: string
  source_name: string
  source_id: number
  category_slug?: string
  category_name?: string
  author?: string
  published_at?: string
  original_url?: string
  image_url?: string
  status: string
}

const newsList = ref<NewsItem[]>([])
const loading = ref(false)
const currentPage = ref(1)
const pageSize = 20
const total = ref(0)
const keyword = ref('')
const statusFilter = ref('')

function statusTagType(status: string): '' | 'success' | 'warning' | 'danger' | 'info' {
  switch (status) {
    case 'published': return 'success'
    case 'archived': return 'warning'
    case 'removed': return 'danger'
    default: return 'info'
  }
}

function statusLabel(status: string): string {
  switch (status) {
    case 'published': return '已发布'
    case 'archived': return '已归档'
    case 'removed': return '已下架'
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

async function fetchNews() {
  loading.value = true
  try {
    const response = await adminListNews({
      page: currentPage.value,
      page_size: pageSize,
      keyword: keyword.value || undefined,
      status_filter: statusFilter.value || undefined,
    })
    const data = response.data
    newsList.value = data.items || []
    total.value = data.total || 0
  } catch (error) {
    console.error('Failed to fetch news:', error)
    ElMessage.error('获取新闻列表失败')
  } finally {
    loading.value = false
  }
}

async function handleArchive(id: number) {
  try {
    await adminUpdateNewsStatus(id, 'archived')
    ElMessage.success('新闻已归档')
    await fetchNews()
  } catch (error) {
    ElMessage.error('操作失败')
    console.error('Failed to archive news:', error)
  }
}

async function handleRemove(id: number) {
  try {
    await ElMessageBox.confirm(
      '确定要下架这条新闻吗？下架后前台将不再显示。',
      '确认下架',
      { type: 'warning' }
    )
    await adminUpdateNewsStatus(id, 'removed')
    ElMessage.success('新闻已下架')
    await fetchNews()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('下架失败')
      console.error('Failed to remove news:', error)
    }
  }
}

async function handlePublish(id: number) {
  try {
    await adminUpdateNewsStatus(id, 'published')
    ElMessage.success('新闻已恢复发布')
    await fetchNews()
  } catch (error) {
    ElMessage.error('恢复失败')
    console.error('Failed to publish news:', error)
  }
}

onMounted(() => {
  fetchNews()
})
</script>

<style scoped>
.admin-news-view {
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
