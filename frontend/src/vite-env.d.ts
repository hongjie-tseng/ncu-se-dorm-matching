/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "false" = 登入頁不顯示 Demo 測試帳號（公開部署用） */
  readonly VITE_SHOW_DEMO_ACCOUNTS?: string;
}
