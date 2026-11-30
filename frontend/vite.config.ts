import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
// 開發時 /api 轉發到本機 FastAPI
export default defineConfig({ plugins: [react()], server: { proxy: { "/api": "http://localhost:8000" } } });
