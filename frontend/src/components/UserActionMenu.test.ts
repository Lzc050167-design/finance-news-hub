// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import UserActionMenu from './UserActionMenu.vue'
import CommentItem from './CommentItem.vue'
import { getUserProfile, followUser, unfollowUser } from '@/api/users'
import { sendMessage } from '@/api/messages'

const { authState, pushMock } = vi.hoisted(() => ({
  authState: {
    isLoggedIn: true,
    user: { id: 1, username: 'me', email: 'me@example.test', role: 'user', is_active: true },
  },
  pushMock: vi.fn(),
}))

vi.mock('@/stores/auth', () => ({ useAuthStore: () => authState }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: pushMock }) }))
vi.mock('element-plus', async () => {
  const actual = await vi.importActual<typeof import('element-plus')>('element-plus')
  return { ...actual, ElMessage: { info: vi.fn(), success: vi.fn(), error: vi.fn() } }
})
vi.mock('@/api/users', () => ({ getUserProfile: vi.fn(), followUser: vi.fn(), unfollowUser: vi.fn() }))
vi.mock('@/api/messages', () => ({ sendMessage: vi.fn() }))

const ElPopoverStub = {
  props: ['visible'],
  emits: ['update:visible', 'show'],
  watch: {
    visible(value: boolean) {
      if (value) (this as any).$emit('show')
    },
  },
  template: '<div class="popover-stub"><div class="popover-ref"><slot name="reference" /></div><div v-if="visible" class="popover-content"><slot /></div></div>',
}

const ElDialogStub = {
  props: ['modelValue'],
  emits: ['update:modelValue', 'closed'],
  watch: {
    modelValue(value: boolean) {
      if (!value) {
        const vm = this as any
        vm.$nextTick(() => vm.$emit('closed'))
      }
    },
  },
  template: '<div v-if="modelValue" class="dialog-stub" role="dialog"><slot /><div class="dialog-footer"><slot name="footer" /></div></div>',
}

const ElButtonStub = {
  props: ['disabled'],
  emits: ['click'],
  template: '<button class="stub-button" :disabled="disabled" @click="$emit(\'click\')"><slot /></button>',
}

const ElInputStub = {
  props: ['modelValue'],
  emits: ['update:modelValue'],
  template: '<textarea class="stub-input" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
}

function mountMenu(userId = 2, username = 'vivi') {
  return mount(UserActionMenu, {
    props: { userId, username },
    global: {
      stubs: {
        ElPopover: ElPopoverStub,
        ElDialog: ElDialogStub,
        ElButton: ElButtonStub,
        ElInput: ElInputStub,
      },
    },
  })
}

async function openMenu(wrapper: ReturnType<typeof mountMenu>) {
  const popover = wrapper.findComponent(ElPopoverStub)
  popover.vm.$emit('update:visible', true)
  await flushPromises()
  return wrapper
}

const { ElMessage } = vi.mocked(await import('element-plus'))

describe('UserActionMenu', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    authState.isLoggedIn = true
    authState.user = { id: 1, username: 'me', email: 'me@example.test', role: 'user', is_active: true }
  })

  it('loads follow state when the menu opens', async () => {
    vi.mocked(getUserProfile).mockResolvedValue({ data: { is_following: true } } as any)
    const wrapper = await openMenu(mountMenu())
    expect(getUserProfile).toHaveBeenCalledWith(2)
    expect(wrapper.text()).toContain('取消关注')
    wrapper.unmount()
  })

  it('follows and updates the label', async () => {
    vi.mocked(getUserProfile).mockResolvedValue({ data: { is_following: false } } as any)
    vi.mocked(followUser).mockResolvedValue({} as any)
    const wrapper = await openMenu(mountMenu())
    await wrapper.findAll('.stub-button').find(button => button.text() === '关注')!.trigger('click')
    await flushPromises()
    expect(followUser).toHaveBeenCalledWith(2)
    expect(ElMessage.success).toHaveBeenCalledWith('关注成功')
    expect(wrapper.text()).toContain('取消关注')
    wrapper.unmount()
  })

  it('unfollows and keeps the label correct on failure without double requests', async () => {
    vi.mocked(getUserProfile).mockResolvedValue({ data: { is_following: true } } as any)
    vi.mocked(unfollowUser).mockRejectedValue({ response: { data: { detail: '测试取消失败' } } })
    const wrapper = await openMenu(mountMenu())
    await wrapper.findAll('.stub-button').find(button => button.text() === '取消关注')!.trigger('click')
    await flushPromises()
    expect(unfollowUser).toHaveBeenCalledTimes(1)
    expect(ElMessage.error).toHaveBeenCalledWith('测试取消失败')
    expect(wrapper.text()).toContain('取消关注')
    wrapper.unmount()
  })

  it('shows a hint and disables only follow when the profile load fails', async () => {
    vi.mocked(getUserProfile).mockRejectedValue(new Error('network'))
    const wrapper = await openMenu(mountMenu())
    expect(wrapper.text()).toContain('关注状态加载失败，请关闭后重试')
    expect(wrapper.findAll('.stub-button').find(button => button.text() === '关注')!.attributes('disabled')).toBeDefined()
    expect(wrapper.findAll('.stub-button').find(button => button.text() === '私信')!.attributes('disabled')).toBeUndefined()
    wrapper.unmount()
  })

  it('sends a trimmed message and closes the dialog', async () => {
    vi.mocked(getUserProfile).mockResolvedValue({ data: { is_following: false } } as any)
    vi.mocked(sendMessage).mockResolvedValue({} as any)
    const wrapper = await openMenu(mountMenu())
    await wrapper.findAll('.stub-button').find(button => button.text() === '私信')!.trigger('click')
    await flushPromises()
    const textarea = wrapper.find('.stub-input')
    await textarea.setValue('  你好，想聊一下。  ')
    const sendButton = wrapper.findAll('.stub-button').find(button => button.text() === '发送私信')!
    expect(sendButton.attributes('disabled')).toBeUndefined()
    await sendButton.trigger('click')
    await flushPromises()
    expect(sendMessage).toHaveBeenCalledWith(2, '你好，想聊一下。')
    expect(ElMessage.success).toHaveBeenCalledWith('私信发送成功')
    expect(wrapper.find('.dialog-stub').exists()).toBe(false)
    wrapper.unmount()
  })

  it('keeps the draft open for retry when sending fails', async () => {
    vi.mocked(getUserProfile).mockResolvedValue({ data: { is_following: false } } as any)
    vi.mocked(sendMessage).mockRejectedValueOnce({ response: { data: { detail: '测试发送失败' } } })
    vi.mocked(sendMessage).mockResolvedValueOnce({} as any)
    const wrapper = await openMenu(mountMenu())
    await wrapper.findAll('.stub-button').find(button => button.text() === '私信')!.trigger('click')
    await flushPromises()
    await wrapper.find('.stub-input').setValue('重试内容')
    await wrapper.findAll('.stub-button').find(button => button.text() === '发送私信')!.trigger('click')
    await flushPromises()
    expect(ElMessage.error).toHaveBeenCalledWith('测试发送失败')
    expect(wrapper.find('.dialog-stub').exists()).toBe(true)
    expect((wrapper.find('.stub-input').element as HTMLTextAreaElement).value).toBe('重试内容')
    await wrapper.findAll('.stub-button').find(button => button.text() === '发送私信')!.trigger('click')
    await flushPromises()
    expect(sendMessage).toHaveBeenCalledTimes(2)
    expect(wrapper.find('.dialog-stub').exists()).toBe(false)
    wrapper.unmount()
  })

  it('keeps send disabled for blank content', async () => {
    vi.mocked(getUserProfile).mockResolvedValue({ data: { is_following: false } } as any)
    const wrapper = await openMenu(mountMenu())
    await wrapper.findAll('.stub-button').find(button => button.text() === '私信')!.trigger('click')
    await flushPromises()
    const sendButton = wrapper.findAll('.stub-button').find(button => button.text() === '发送私信')!
    expect(sendButton.attributes('disabled')).toBeDefined()
    await wrapper.find('.stub-input').setValue('   ')
    expect(sendButton.attributes('disabled')).toBeDefined()
    await sendButton.trigger('click')
    expect(sendMessage).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('redirects guests to login without touching protected APIs', async () => {
    authState.isLoggedIn = false
    authState.user = null as any
    const wrapper = await openMenu(mountMenu())
    expect(getUserProfile).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('登录后即可私信和关注')
    await wrapper.findAll('.stub-button').find(button => button.text() === '私信')!.trigger('click')
    expect(pushMock).toHaveBeenCalledWith('/login')
    expect(sendMessage).not.toHaveBeenCalled()
    await openMenu(wrapper)
    await wrapper.findAll('.stub-button').find(button => button.text() === '关注')!.trigger('click')
    expect(followUser).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('renders a plain label for the current user without any menu', async () => {
    const wrapper = mountMenu(1, 'me')
    await flushPromises()
    expect(wrapper.find('.popover-ref button').exists()).toBe(false)
    expect(wrapper.find('.user-nickname-self').text()).toBe('me')
    expect(getUserProfile).not.toHaveBeenCalled()
    wrapper.unmount()
  })
})

describe('CommentItem nickname wiring', () => {
  const comment = {
    id: 11, news_id: 32, user_id: 2, username: 'vivi', content: '内容',
    status: 'active', parent_id: null, reply_to_user_id: null, reply_to_username: null,
    created_at: '2026-11-20T14:50:00Z',
  }

  beforeEach(() => {
    vi.clearAllMocks()
    authState.isLoggedIn = true
    authState.user = { id: 1, username: 'me', email: 'me@example.test', role: 'user', is_active: true }
  })

  function mountComment(overrides: Record<string, unknown> = {}) {
    return mount(CommentItem, {
      props: { comment: { ...comment, ...overrides } },
      global: {
        stubs: {
          UserActionMenu: { props: ['userId', 'username'], template: '<span class="menu-stub">{{ username }}#{{ userId }}</span>' },
          ElButton: ElButtonStub,
          RouterLink: { template: '<a><slot /></a>' },
        },
      },
    })
  }

  it('wires the author nickname to the author user id', () => {
    const wrapper = mountComment()
    expect(wrapper.find('.comment-author.menu-stub').text()).toBe('vivi#2')
    wrapper.unmount()
  })

  it('wires the reply target nickname to the replied-to user id', () => {
    const wrapper = mountComment({ reply_to_user_id: 7, reply_to_username: 'target' })
    expect(wrapper.find('.reply-to .menu-stub').text()).toBe('target#7')
    wrapper.unmount()
  })

  it('falls back to plain text when the reply target id is missing', () => {
    const wrapper = mountComment({ reply_to_username: 'ghost' })
    expect(wrapper.find('.reply-to').text()).toContain('ghost')
    expect(wrapper.find('.reply-to .menu-stub').exists()).toBe(false)
    wrapper.unmount()
  })

  it('keeps reply and delete events working', async () => {
    const wrapper = mountComment({ user_id: 1 })
    await wrapper.findAll('.stub-button').find(button => button.text() === '回复')!.trigger('click')
    expect(wrapper.emitted('reply')).toBeTruthy()
    await wrapper.findAll('.stub-button').find(button => button.text() === '删除')!.trigger('click')
    expect(wrapper.emitted('delete')).toBeTruthy()
    wrapper.unmount()
  })
})
