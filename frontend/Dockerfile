# 第一階段：打包前端（build context 為專案根目錄，見 docker-compose.yml 的 web 服務）
FROM node:20-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 第二階段：Nginx 託管靜態檔，並把 /api 轉給後端
FROM nginx:1.27-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
