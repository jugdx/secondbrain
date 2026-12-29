# --- Stage 1: build the app (pnpm + Vite) ---
FROM node:22-slim AS builder

WORKDIR /app
RUN npm install -g pnpm@10.28.0

# Dependencies first: this layer stays cached as long as the lockfile does not change.
COPY pnpm-lock.yaml pnpm-workspace.yaml .npmrc ./
RUN pnpm fetch

COPY . .
RUN pnpm install --offline --frozen-lockfile
RUN pnpm --filter @brain/web run build

# --- Stage 2: nginx serves the app and proxies /api to the notes server ---
FROM nginx:alpine

COPY --from=builder /app/apps/web/dist /usr/share/nginx/html
COPY nginx/nginx.conf /etc/nginx/conf.d/default.conf
COPY nginx/security-headers.conf /etc/nginx/snippets/security-headers.conf

EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
