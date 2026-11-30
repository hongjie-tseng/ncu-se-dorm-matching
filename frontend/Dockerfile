# 第一階段：打包前端（build context 為專案根目錄，見 docker-compose.yml 的 web 服務）
FROM node:20-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# 公開部署時設 false，登入頁就不顯示 Demo 帳號（由 docker-compose.yml 從根目錄 .env 帶入）
ARG VITE_SHOW_DEMO_ACCOUNTS=true
ENV VITE_SHOW_DEMO_ACCOUNTS=$VITE_SHOW_DEMO_ACCOUNTS
RUN npm run build

# 第二階段：Nginx 託管靜態檔，並把 /api 轉給後端
FROM nginx:1.27-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
