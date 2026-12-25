FROM node:22.13.0-alpine3.21 AS build
WORKDIR /workspace
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY packages/web/package.json packages/web/
RUN npm install -g pnpm@10.17.0 && pnpm install --frozen-lockfile --filter @trace/web
COPY packages/web/ packages/web/
COPY packages/contracts/ packages/contracts/
RUN pnpm build

FROM nginx:1.28-alpine
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /workspace/packages/web/dist/ /usr/share/nginx/html/
